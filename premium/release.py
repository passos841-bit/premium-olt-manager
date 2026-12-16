"""Autorização temporária de escrita: uma por vez, um equipamento, um uso. Criada só no servidor."""
import time

from .db import now_iso

TTL = 600


class Releases:
    def __init__(self, db):
        self.db = db

    def create(self, kind, op, actor):
        until = int(time.time()) + TTL
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            tx.execute("DELETE FROM write_release")  # nunca há duas
            tx.execute("INSERT INTO write_release(slot,kind,op_id,olt_id,serial,pon,onu_id,commands_hash,actor,"
                       "expires_at,used_at) VALUES(1,?,?,?,?,?,?,?,?,?,NULL)", kind, op["op_id"], op["olt_id"],
                       op["serial"], op["pon"], op["onu_id"], op["commands_hash"], actor[:64], until)
        return until

    def _match(self, kind, op):
        return ("kind=? AND op_id=? AND olt_id=? AND serial=? AND pon=? AND onu_id=? AND commands_hash=? "
                "AND used_at IS NULL AND expires_at>?",
                (kind, op["op_id"], op["olt_id"], op["serial"], op["pon"], op["onu_id"], op["commands_hash"],
                 int(time.time())))

    def until(self, kind, op):
        clause, values = self._match(kind, op)
        with self.db.transaction() as tx:
            row = tx.one(f"SELECT expires_at FROM write_release WHERE {clause}", *values)
        return row["expires_at"] if row else None

    def consume(self, kind, op):
        clause, values = self._match(kind, op)
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            return tx.execute(f"UPDATE write_release SET used_at=? WHERE {clause}", now_iso(), *values).rowcount == 1

    def revoke_all(self):
        with self.db.transaction(write=True) as tx:
            tx.execute("DELETE FROM write_release")

    def revoke(self, op_id):
        with self.db.transaction(write=True) as tx:
            tx.execute("DELETE FROM write_release WHERE op_id=?", op_id)
