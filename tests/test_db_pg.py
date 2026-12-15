"""Opt-in only. Run against a disposable, empty premium_test PostgreSQL database."""

import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.parse import quote, urlsplit

from premium.auth import Auth
from premium.db import Conflict, Database
from premium.inventory import Inventory
from premium.zte import fixture

_TEST_DSN = os.environ.get("PREMIUM_TEST_POSTGRES_URL")


def _validate_target(dsn):
    parsed = urlsplit(dsn)
    if (parsed.scheme != "postgresql" or not parsed.hostname
            or parsed.path != "/premium_test" or parsed.query or parsed.fragment
            or any(c in dsn for c in "?#\n\r")):
        raise ValueError("Exige URL PostgreSQL exclusiva do banco premium_test, sem parâmetros.")


class TargetTests(unittest.TestCase):
    def test_reject_non_test_targets(self):
        for dsn in ("postgresql://db/premium", "postgresql://db/premium_test?dbname=premium",
                    "postgresql://db/premium_test#other", "postgresql:///premium_test",
                    "sqlite:///premium_test"):
            with self.assertRaises(ValueError):
                _validate_target(dsn)


@unittest.skipUnless(_TEST_DSN, "Defina PREMIUM_TEST_POSTGRES_URL para um banco descartável.")
class PostgresIntegration(unittest.TestCase):
    def setUp(self):
        _validate_target(_TEST_DSN)
        import psycopg
        from psycopg import sql

        schema = "premium_it_" + secrets.token_hex(12)
        self.connection = psycopg.connect(_TEST_DSN, autocommit=True, connect_timeout=5)
        self.addCleanup(self.connection.close)
        self.assertEqual(self.connection.execute("SELECT current_database()").fetchone(),
                         ("premium_test",))
        ident = sql.Identifier(schema)
        self.connection.execute(sql.SQL("CREATE SCHEMA {}").format(ident))
        self.addCleanup(self.connection.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(ident))
        self.db = Database(_TEST_DSN + "?options=" + quote("-csearch_path=" + schema))
        with self.db.transaction() as tx:
            self.assertEqual(tx.one("SELECT current_database() AS db, current_schema() AS s"),
                             {"db": "premium_test", "s": schema})
        self.db.init()

    def test_postgres_migration_login_import_and_concurrent_reserve(self):
        self.db.init()
        auth = Auth(self.db)
        pw = secrets.token_urlsafe(24)
        auth.create("noc", pw, "operator")
        token = auth.login("noc", pw, "local")
        self.assertEqual(auth.user(token)["role"], "operator")
        auth.logout(token)
        self.assertIsNone(auth.user(token))

        inv = Inventory(self.db)
        inv.save_olt(dict(id="lab", interval=900, max_onus=128, enabled=True))
        batch = fixture()
        batch["pending"].append(dict(batch["pending"][0], serial="TEST00000002"))
        inv.merge("lab", batch)
        self.assertEqual(len(inv.snapshot("lab")["onus"]), 2)
        barrier = Barrier(2)

        def claim(index):
            barrier.wait(timeout=5)
            try:
                inv.reserve("lab", "1/8/1", 1, f"TEST0000000{index}", f"user{index}")
                return True
            except Conflict:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(claim, [1, 2])), 1)
        self.assertNotIn(1, inv.available("lab", "1/8/1"))
        inv.failure("lab", "timeout")
        self.assertEqual(inv.snapshot("lab")["onus"][0]["state"], "unknown")
