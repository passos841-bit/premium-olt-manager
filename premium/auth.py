"""Local credentials and revocable server-side sessions, with no network calls."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time

from .db import Conflict, Database

ROLES = ("admin", "operator", "viewer")
SESSION_SECONDS = 8 * 3600
IDLE_SECONDS = 30 * 60
ATTEMPT_WINDOW = 15 * 60
_USERNAME = re.compile(r"[A-Za-z0-9_.-]{3,48}")
_HASH_SLOTS = threading.BoundedSemaphore(2)
_HASH_VERSION = "scrypt-131072-8-1"
_DUMMY = f"{_HASH_VERSION}${secrets.token_hex(16)}${secrets.token_hex(32)}"


class RateLimited(PermissionError):
    pass


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _hash(password, salt):
    with _HASH_SLOTS:
        key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**17,
                             r=8, p=1, maxmem=256 * 1024**2, dklen=32)
    return f"{_HASH_VERSION}${salt}${key.hex()}"


def _valid_password(password):
    return isinstance(password, str) and 14 <= len(password) <= 128 and not password.isspace()


def _username(name):
    if not isinstance(name, str) or not _USERNAME.fullmatch(name):
        raise ValueError("Informe de 3 a 48 letras, números, pontos, hífens ou sublinhados.")
    return name.lower()


class Auth:
    def __init__(self, db: Database):
        self.db = db

    def create(self, username, password, role, actor="system"):
        name = _username(username)
        if not _valid_password(password):
            raise ValueError("A senha precisa ter de 14 a 128 caracteres.")
        if role not in ROLES:
            raise ValueError("Função inválida.")
        encoded = _hash(password, secrets.token_hex(16))
        with self.db.transaction(write=True) as tx:
            tx.lock("accounts")
            inserted = tx.execute(
                "INSERT INTO accounts(username,password_hash,role) VALUES(?,?,?) "
                "ON CONFLICT(username) DO NOTHING", name, encoded, role,
            )
            if inserted.rowcount != 1:
                raise Conflict("Usuário já cadastrado.")
            tx.audit(actor, "user.create", f"{name} ({role})")

    def users(self):
        with self.db.transaction() as tx:
            rows = tx.all("SELECT username,role,active FROM accounts ORDER BY username")
            return [dict(r, active=bool(r["active"])) for r in rows]

    def disable(self, username, actor="system"):
        name = _username(username)
        with self.db.transaction(write=True) as tx:
            tx.lock("accounts")
            row = tx.one("SELECT role FROM accounts WHERE username=? AND active=1", name)
            if not row:
                raise ValueError("Usuário inexistente ou inativo.")
            if row["role"] == "admin" and not tx.one(
                "SELECT username FROM accounts WHERE role='admin' AND active=1 AND username<>?", name
            ):
                raise Conflict("É necessário manter um administrador ativo.")
            tx.execute("UPDATE accounts SET active=0 WHERE username=?", name)
            tx.execute("DELETE FROM sessions WHERE username=?", name)
            tx.audit(actor, "user.disable", name)

    def _begin_attempt(self, name, ip):
        # Reserve one slot before scrypt, even for a missing account. This bounds
        # concurrent attempts without holding any locks during password hashing.
        at = int(time.time())
        attempt_id = secrets.token_hex(16)
        who, peer = _digest(name), _digest(ip)
        with self.db.transaction(write=True) as tx:
            tx.lock("attempts")
            tx.execute("DELETE FROM attempts WHERE at<=?", at - ATTEMPT_WINDOW)
            by_user = tx.one("SELECT COUNT(*) AS n FROM attempts WHERE account_digest=?", who)
            by_peer = tx.one("SELECT COUNT(*) AS n FROM attempts WHERE peer_digest=?", peer)
            if by_user["n"] >= 5 or by_peer["n"] >= 25:
                raise RateLimited("Limite de tentativas atingido. Aguarde até 15 minutos.")
            tx.execute("INSERT INTO attempts VALUES(?,?,?,?)", attempt_id, who, peer, at)
            account = tx.one("SELECT password_hash FROM accounts WHERE username=? AND active=1", name)
        return attempt_id, account

    def login(self, username, password, ip):
        try:
            name = _username(username)
        except ValueError:
            name = ""
        attempt_id, account = self._begin_attempt(name, ip)
        encoded = account["password_hash"] if account else _DUMMY
        supplied = _hash(password if _valid_password(password) else "", encoded.split("$")[1])
        valid = hmac.compare_digest(encoded, supplied) and account is not None

        with self.db.transaction(write=True) as tx:
            tx.lock("accounts")
            if valid and tx.one(
                "SELECT username FROM accounts WHERE username=? AND active=1 AND password_hash=?",
                name, encoded,
            ):
                token = secrets.token_urlsafe(32)
                at = int(time.time())
                tx.execute("DELETE FROM attempts WHERE attempt_id=?", attempt_id)
                tx.execute("DELETE FROM sessions WHERE expires_at<=? OR last_seen<=?",
                           at, at - IDLE_SECONDS)
                tx.execute("INSERT INTO sessions(digest,username,expires_at,last_seen) VALUES(?,?,?,?)",
                           _digest(token), name, at + SESSION_SECONDS, at)
                tx.audit(name, "login.success")
                return token
            tx.audit(name if account else "anonymous", "login.failure")
        # Raise only after the failed-attempt audit has committed.
        raise PermissionError("Usuário ou senha inválidos.")

    def confirm(self, username, password, ip):
        """Repetir a senha antes de uma confirmação sensível, com o mesmo limite de tentativas."""
        attempt_id, account = self._begin_attempt(username, ip)
        encoded = account["password_hash"] if account else _DUMMY
        supplied = _hash(password if _valid_password(password) else "", encoded.split("$")[1])
        valid = hmac.compare_digest(encoded, supplied) and account is not None
        if valid:
            with self.db.transaction(write=True) as tx:
                tx.execute("DELETE FROM attempts WHERE attempt_id=?", attempt_id)
        return valid

    def user(self, token):
        if not isinstance(token, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token):
            return None
        at = int(time.time())
        digest = _digest(token)
        with self.db.transaction() as tx:
            row = tx.one(
                "SELECT a.username,a.role,s.last_seen FROM accounts a "
                "JOIN sessions s ON a.username=s.username "
                "WHERE s.digest=? AND a.active=1 AND s.expires_at>? AND s.last_seen>?",
                digest, at, at - IDLE_SECONDS,
            )
        if row and at - row.pop("last_seen") >= 30:
            with self.db.transaction(write=True) as tx:
                renewed = tx.execute("UPDATE sessions SET last_seen=? WHERE digest=? AND expires_at>? "
                                     "AND last_seen>?", at, digest, at, at - IDLE_SECONDS)
                if renewed.rowcount != 1:
                    return None
        return row

    def logout(self, token):
        if not isinstance(token, str):
            return
        digest = _digest(token)
        with self.db.transaction(write=True) as tx:
            row = tx.one("SELECT username FROM sessions WHERE digest=?", digest)
            if row:
                tx.execute("DELETE FROM sessions WHERE digest=?", digest)
                tx.audit(row["username"], "logout")
