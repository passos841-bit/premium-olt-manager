"""Single scheduler for the web process. No arbitrary work queue or write paths."""
import threading
import time
from datetime import datetime

from . import settings
from .db import Conflict, DatabaseError

BATCH = 5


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
        self.next_try = {}
        self.stop = threading.Event()

    def request(self, oid, actor):
        with self.guard:
            olt = next((o for o in self.inventory.olts() if o["id"] == oid), None)
            if not olt or not olt["enabled"]:
                raise Conflict("Coleta desabilitada para este equipamento.")
            when = olt.get("last_attempt") or olt.get("last_sync")
            last = datetime.fromisoformat(when).timestamp() if when else 0
            if (oid in self.active or time.time() < max(last + olt["interval"], self.next_try.get(oid, 0))):
                raise Conflict("Aguarde o intervalo da coleta ou o fim da sincronização.")
            if len(self.active) >= 2:
                raise Conflict("Aguarde o fim das coletas em andamento.")
            self.db.audit(actor, "sync.request", oid)
            self.active.add(oid)
            self.next_try[oid] = time.time() + olt["interval"]
            thread = threading.Thread(target=self.run, args=(olt,), name="sync-" + oid, daemon=True)
            thread.start()
            return thread

    def run(self, olt):
        oid = olt["id"]
        error = "Confira o vínculo local, as permissões e os arquivos de autenticação."
        try:
            device, login, enable = self.load(olt)
            error = "Coleta interrompida. Verifique acesso SSH, chave, prompt e completude da resposta."
            previous = self.inventory.snapshot(oid)
            cursor = olt.get("cursor", 0)
            sample = self.collect(device, login, enable, previous, cursor=cursor, batch=BATCH)
            if sample.get("partial") or not sample.get("ports") or not sample.get("cards"):
                raise ValueError("Coleta incompleta")
            self.inventory.merge(oid, sample, cursor=(cursor + BATCH) % max(1, len(sample["onus"])))
        except Exception:
            # Never log tracebacks from interactive SSH or secret loading.
            try:
                self.inventory.failure(oid, error)
            except DatabaseError:
                pass  # old snapshot ages out and the loop retries after recovery
        finally:
            with self.guard:
                self.active.discard(oid)

    def tick(self):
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
