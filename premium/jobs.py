"""Leituras longas da OLT fora da requisição HTTP, com progresso consultável.

Vivem na memória do processo único do painel: uma reinicialização as encerra, e como só leem,
nada fica pela metade. O resultado durável é a operação gravada no banco.
"""
import threading
import time
import uuid

from .db import Conflict

KEEP = 20
WAIT_COLLECTION = 240


class Jobs:
    def __init__(self, service):
        self.service = service
        self.guard = threading.Lock()
        self.items = {}

    def _view(self, job):
        out = {k: v for k, v in job.items() if k not in ("key", "started", "finished")}
        out["seconds"] = round((job["finished"] or time.monotonic()) - job["started"])
        return out

    def get(self, job_id):
        with self.guard:
            job = self.items.get(job_id) if isinstance(job_id, str) else None
            if not job:
                raise ValueError("Leitura não encontrada. O painel pode ter reiniciado; nada foi alterado.")
            return self._view(job)

    def active(self):
        with self.guard:
            return [self._view(j) for j in self.items.values() if j["state"] == "running"]

    def _new(self, kind, oid, key, **values):
        job = dict(job_id=uuid.uuid4().hex, kind=kind, olt_id=oid, key=key, state="running", step="Iniciando",
                   done=0, total=0, op_id=None, error=None, started=time.monotonic(), finished=None)
        job.update(values)
        self.items[job["job_id"]] = job
        for old in [i for i, j in self.items.items() if j["state"] != "running"][:-KEEP]:
            del self.items[old]
        return job

    def finished(self, kind, oid, op_id):
        """Pedido cujo resultado já existe: responde sem tocar na OLT."""
        with self.guard:
            job = self._new(kind, oid, (kind, op_id), state="done", op_id=op_id, step="Já estava pronta")
            job["finished"] = job["started"]
            return self._view(job)

    def start(self, kind, oid, key, work):
        """Um pedido igual em andamento é devolvido; um diferente na mesma OLT é recusado."""
        with self.guard:
            for job in self.items.values():
                if job["state"] == "running" and job["olt_id"] == oid:
                    if job["key"] == key:
                        return self._view(job)
                    raise Conflict("Já há uma leitura em andamento nesta OLT. Aguarde terminar.")
            job = self._new(kind, oid, key)
            view = self._view(job)
        threading.Thread(target=self._run, args=(job, work), name="job-" + kind, daemon=True).start()
        return view

    def update(self, job, **values):
        with self.guard:
            job.update(values)

    def wait_turn(self, job):
        """Uma coleta em curso termina primeiro, em vez de o pedido ser recusado."""
        scheduler, oid = self.service.scheduler, job["olt_id"]
        deadline = time.monotonic() + WAIT_COLLECTION
        with scheduler.admin_waiting(oid):
            while oid in scheduler.active:
                if time.monotonic() >= deadline:
                    raise Conflict("A coleta não terminou a tempo. Tente novamente.")
                self.update(job, step="Interrompendo a coleta automática para atender agora")
                time.sleep(0.1)

    def _run(self, job, work):
        try:
            op_id = work(job)
            self.update(job, state="done", op_id=op_id, step="Concluída", finished=time.monotonic())
        except (Conflict, ValueError) as error:
            self.update(job, state="failed", error=str(error), finished=time.monotonic())
        except Exception:
            # Sem detalhes: exceções de SSH ou de banco podem carregar valores sensíveis.
            self.update(job, state="failed", error="Falha inesperada na leitura. Nada foi alterado.",
                        finished=time.monotonic())
