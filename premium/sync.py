"""Single scheduler for the web process. No arbitrary work queue or write paths."""
import threading
import time
from contextlib import contextmanager, nullcontext
from datetime import datetime

from . import settings
from .db import Conflict, DatabaseError, now_iso
from .zte import Preempted, TransportError

# ONUs com detalhe lido por ciclo óptico. Medido em 15/12/2026: ≈1,8 s por ONU,
# então 15 ONUs somam ≈27 s de uma sessão única a cada optical_interval.
BATCH = 15
PREEMPT_WAIT = 60.0      # uma coleta cede em segundos; isto é só o limite
RESUME_AFTER = 120       # coleta interrompida volta depois que o administrador terminar


class Scheduler:
    def __init__(self, inventory, db, collect=None, load=settings.credentials):
        self.inventory = inventory
        self.db = db
        if collect is None:
            from .zte import collect
        self.collect = collect
        self.load = load
        self.guard = threading.RLock()
        self.active = set()
        self.collecting = set()  # quem, em active, é coleta automática e pode ser interrompida
        self.urgent = {}         # OLT -> pedidos administrativos esperando a vez
        self.next_try = {}
        self.pending_failures = {}
        self.stop = threading.Event()
        self.last_maintenance = 0.0
        self.next_discovery = {}

    @contextmanager
    def admin_waiting(self, oid):
        """Enquanto ativo, a coleta em curso nesta OLT larga a sessão e nenhuma nova começa."""
        with self.guard:
            self.urgent[oid] = self.urgent.get(oid, 0) + 1
        try:
            yield
        finally:
            with self.guard:
                self.urgent[oid] -= 1

    @contextmanager
    def exclusive(self, oid, *, priority=True):
        """Uma única atividade por OLT: coleta, descoberta, conferência ou autorização."""
        deadline = time.monotonic() + PREEMPT_WAIT
        with self.admin_waiting(oid) if priority else nullcontext():
            while True:
                with self.guard:
                    if oid not in self.active:
                        self.active.add(oid)
                        break
                    preempting = priority and oid in self.collecting
                if not preempting or time.monotonic() >= deadline:
                    raise Conflict("Há uma coleta ou operação em andamento nesta OLT. Aguarde.")
                time.sleep(0.1)
        try:
            yield
        finally:
            with self.guard:
                self.active.discard(oid)

    def discover_due(self, oid):
        """Reserva a vez da busca manual de ONUs não autorizadas, no máximo uma por minuto."""
        with self.guard:
            if time.monotonic() < self.next_discovery.get(oid, 0):
                raise Conflict("Aguarde um minuto entre as buscas.")
            self.next_discovery[oid] = time.monotonic() + 60

    def request(self, oid, actor):
        with self.guard:
            olt = next((o for o in self.inventory.olts() if o["id"] == oid), None)
            if not olt or not olt["enabled"]:
                raise Conflict("Coleta desabilitada para este equipamento.")
            when = olt.get("last_attempt") or olt.get("last_sync")
            last = datetime.fromisoformat(when).timestamp() if when else 0
            if (oid in self.active or self.urgent.get(oid) or time.time() < max(last + olt["interval"], self.next_try.get(oid, 0))):
                raise Conflict("Aguarde o intervalo da coleta ou o fim da sincronização.")
            if len(self.active) >= 2:
                raise Conflict("Aguarde o fim das coletas em andamento.")
            self.db.audit(actor, "sync.request", oid)
            self.active.add(oid)
            self.collecting.add(oid)
            self.next_try[oid] = time.time() + olt["interval"]
            thread = threading.Thread(target=self.run, args=(olt, self._kind(olt)), name="sync-" + oid, daemon=True)
            thread.start()
            return thread

    @staticmethod
    def _kind(olt):
        """Ciclo óptico (Rx em lote e detalhes) quando vence optical_interval; senão só estado."""
        last = olt.get("last_optical")
        if not last or time.time() >= datetime.fromisoformat(last).timestamp() + olt.get("optical_interval", 1800):
            return "optical"
        return "state"

    def _report_failure(self, oid, error, *, offline=False):
        at = now_iso()
        try:
            self.inventory.failure(oid, error, offline=offline, at=at)
        except DatabaseError:
            # Retry only this local status update, never any commands.
            with self.guard:
                self.pending_failures[oid] = (at, error, offline)

    def _measure(self, oid, kind, started, sample, ok):
        metrics = (sample or {}).get("metrics", {})
        try:
            self.inventory.record_run(oid, kind, metrics.get("seconds", time.monotonic() - started),
                                      metrics.get("commands", 0), len((sample or {}).get("onus", [])), ok)
        except (DatabaseError, ValueError):
            pass  # A medição nunca interfere na coleta.

    def run(self, olt, kind="optical"):
        oid = olt["id"]
        optical = kind == "optical"
        started, sample = time.monotonic(), None
        try:
            try:
                device, login, enable = self.load(olt)
            except (OSError, ValueError):
                self._report_failure(oid, "Confira o vínculo local, as permissões e os arquivos de autenticação.")
                return
            with self.guard:
                self.collecting.add(oid)
            device = dict(device, yield_to=lambda: bool(self.urgent.get(oid)))
            previous = self.inventory.snapshot(oid)
            cursor = olt.get("cursor", 0)
            sample = self.collect(device, login, enable, previous, cursor=cursor,
                                  batch=BATCH if optical else 0, rx=optical)
            if sample.get("partial") or not sample.get("ports") or not sample.get("cards"):
                raise ValueError("Coleta incompleta")
            self.inventory.merge(oid, sample, cursor=(cursor + BATCH) % max(1, len(sample["onus"])),
                                 optical=optical)
            self._measure(oid, kind, started, sample, True)
        except Preempted:
            with self.guard:  # não é falha: volta depois, sem alarme
                self.next_try[oid] = time.time() + RESUME_AFTER
        except TransportError:
            self._measure(oid, kind, started, None, False)
            self._report_failure(oid, "Conexão SSH indisponível.", offline=True)
        except DatabaseError:
            self._report_failure(oid, "Coleta interrompida por falha no banco de dados.")
        except ValueError:
            self._measure(oid, kind, started, None, False)
            self._report_failure(oid, "Resposta incompleta ou incompatível com o inventário esperado.")
        except Exception:
            # Never log tracebacks from interactive SSH or secret loading.
            self._measure(oid, kind, started, None, False)
            self._report_failure(oid, "Coleta interrompida. Verifique autenticação, chave e prompt da CLI.")
        finally:
            with self.guard:
                self.collecting.discard(oid)
                self.active.discard(oid)

    def maintain(self):
        """Consolida e limpa o histórico de Rx uma vez por hora. Não usa a OLT."""
        if time.monotonic() - self.last_maintenance < 3600 and self.last_maintenance:
            return
        self.last_maintenance = time.monotonic() or 1.0
        try:
            self.inventory.maintain()
        except Exception:
            # Nunca derruba o agendador. Detalhes de banco não vão para logs.
            self.last_maintenance = 0.0  # tenta de novo no próximo ciclo

    def tick(self):
        self.maintain()
        with self.guard:
            for oid, (at, error, offline) in list(self.pending_failures.items()):
                self.inventory.failure(oid, error, offline=offline, at=at)
                del self.pending_failures[oid]
        for olt in self.inventory.olts():
            if olt["enabled"]:
                try:
                    self.request(olt["id"], "scheduler")
                except Conflict:
                    continue

    def loop(self):
        while not self.stop.is_set():
            try:
                self.tick()
            except DatabaseError:
                pass
            self.stop.wait(15)

    def start(self):
        thread = threading.Thread(target=self.loop, name="poll-olts", daemon=True)
        thread.start()
        return thread
