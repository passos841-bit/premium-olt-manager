"""Pure JSON request handler, also exercised without opening network sockets."""
import hashlib
import hmac
import json
from dataclasses import dataclass
from http.cookies import SimpleCookie, CookieError
from .auth import RateLimited
from . import writegate
from .db import Conflict, DatabaseError
from .service import PLAN_FIELDS, fields, require

ROUTES = {
    ("GET", "me"): "Sessão e token de proteção contra CSRF",
    ("GET", "overview"): "Inventário, telemetria e catálogos",
    ("GET", "available"): "Identificadores livres na porta",
    ("GET", "history"): "Últimos eventos da ONU",
    ("GET", "rx"): "Série de potência Rx da ONU por período",
    ("GET", "storage"): "Tamanho e crescimento do histórico de potência",
    ("GET", "audit"): "Auditoria de operações",
    ("GET", "users"): "Contas locais",
    ("POST", "login"): "Autenticar",
    ("POST", "logout"): "Revogar sessão",
    ("POST", "users"): "Cadastrar conta local",
    ("POST", "disable"): "Desativar conta local",
    ("POST", "olts"): "Cadastrar ou atualizar OLT",
    ("POST", "sync"): "Enfileirar sincronização de leitura",
    ("POST", "simulate"): "Simular e reservar ID local",
    ("POST", "discover"): "Buscar agora ONUs não autorizadas (leitura)",
    ("GET", "options"): "Catálogo e combinações observadas para autorizar",
    ("GET", "operations"): "Operações de autorização",
    ("GET", "operation"): "Detalhe e auditoria de uma autorização",
    ("POST", "draft"): "Criar prévia de autorização",
    ("POST", "approve"): "Confirmação administrativa",
    ("POST", "run_simulation"): "Aplicar a autorização confirmada",
    ("POST", "check"): "Verificar a ONU por leitura",
    ("POST", "cancel"): "Cancelar prévia ou confirmação",
    ("POST", "resolve"): "Encerrar falha parcial após reconciliação",
    ("POST", "attest"): "Registrar conferência humana de internet",
    ("GET", "replacements"): "Reprovisionamentos individuais",
    ("GET", "replacement"): "Backup, prévia e auditoria de um reprovisionamento",
    ("POST", "replace_start"): "Gerar backup e prévia de uma operação (leitura)",
    ("POST", "replace_run"): "Confirmar com senha e executar ou retomar",
    ("POST", "onu_live"): "Consultar configuração e sinal agora",
    ("POST", "veip_diagnosis"): "Diagnosticar VEIP de uma autorização interrompida (leitura)",
    ("POST", "veip_recover"): "Reiniciar a HGU confirmada e enviar só o que falta",
    ("GET", "replacement_job"): "Progresso de uma leitura em segundo plano",
    ("GET", "replacement_jobs"): "Leituras em andamento",
    ("POST", "replace_verify"): "Conferir a situação por leitura",
    ("POST", "replace_cancel"): "Cancelar o que não foi executado",
    ("POST", "replace_resolve"): "Encerrar pendência conferida"
}
COOKIE = "__Host-premium"
MAX_BODY = 16384


@dataclass
class Reply:
    status: int
    data: object
    cookie: str | None = None


def csrf(token):
    return hmac.new(token.encode(), b"premium-olt-manager/csrf/v1", hashlib.sha256).hexdigest()


def bad(code, msg):
    return Reply(code, {"detail": msg})


def _invalid_number(value):
    raise ValueError


class Api:
    def __init__(self, service):
        self.service = service

    def handle(self, method, route, headers, ip, query=None, body=b""):
        if (method, route) not in ROUTES:
            return bad(404, "Rota indisponível.")
        if len(body) > MAX_BODY:
            return bad(413, "Corpo da requisição muito grande.")
        data = query or {}
        try:
            if method == "POST":
                if headers.get("content-type", "").split(";")[0].strip() != "application/json":
                    return bad(415, "Envie JSON.")
                if headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
                    return bad(403, "Origem recusada.")
                origin = headers.get("origin")
                if origin and origin != "https://" + headers.get("host", ""):
                    return bad(403, "Origem recusada.")
                try:
                    data = json.loads(body.decode(), parse_constant=_invalid_number)
                    json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
                    if not isinstance(data, dict):
                        raise ValueError
                except (ValueError, RecursionError):
                    return bad(400, "JSON inválido.")
            auth = self.service.auth
            if route == "login":
                fields(data, ["username", "password"])
                token = auth.login(data["username"], data["password"], ip)
                return Reply(200, dict(auth.user(token), csrf=csrf(token), read_only=not writegate.is_open()), token)
            cookies = SimpleCookie()
            cookies.load(headers.get("cookie", ""))
            token = cookies[COOKIE].value if COOKIE in cookies else ""
            user = auth.user(token)
            if not user:
                return bad(401, "Autenticação necessária.")
            if method == "POST" and not hmac.compare_digest(
                    headers.get("x-csrf-token", "").encode(), csrf(token).encode()):
                return bad(403, "Proteção de sessão inválida.")
            if route == "me":
                return Reply(200, dict(user, csrf=csrf(token), read_only=not writegate.is_open()))
            if route == "logout":
                auth.logout(token)
                return Reply(200, {"message": "Sessão encerrada."}, "")
            return Reply(200, self._process(user, method, route, data, ip))
        except RateLimited as exc:
            return bad(429, str(exc))
        except PermissionError:
            return bad(401, "Usuário ou senha inválidos.") if route == "login" else bad(403, "Acesso recusado.")
        except Conflict as exc:
            return bad(409, str(exc))
        except DatabaseError:
            return bad(503, "Banco temporariamente indisponível.")
        except (TypeError, CookieError, OverflowError, UnicodeError):
            return bad(422, "Entrada inválida.")
        except ValueError as exc:
            # Only publish validated, static messages. Built-in address parsing
            # and conversion exceptions may include submitted strings.
            return bad(422, str(exc) if type(exc) is ValueError else "Entrada inválida.")
        except Exception:
            return bad(500, "Operação não concluída.")

    def _provisioning(self, user, route, data, ip):
        flow = self.service.provisioning
        if route == "options":
            require(user, "operator", "admin")
            fields(data, ("olt_id", "pon"))
            return flow.options(self.service.lookup(data["olt_id"])["id"], data["pon"])
        if route == "operations":
            require(user, "operator", "admin")
            fields(data, ())
            return flow.listing()
        if route in ("operation", "check"):
            require(user, "operator", "admin")
            fields(data, ["op_id"])
            return flow.get(data["op_id"]) if route == "operation" else flow.check(user, data["op_id"])
        if route == "draft":
            require(user, "operator", "admin")
            fields(data, PLAN_FIELDS)
            return flow.draft(user, data)
        if route == "cancel":
            require(user, "operator", "admin")
            fields(data, ["op_id"])
            return flow.cancel(user, data["op_id"])
        require(user, "admin")
        if route == "approve":
            fields(data, ["op_id", "serial", "commands_hash", "password", "accept_warnings"])
            return flow.approve(user, data, ip)
        if route == "run_simulation":
            fields(data, ["op_id"])
            return flow.start_execute(user, data["op_id"])
        fields(data, ["op_id", "note"])
        return (flow.resolve if route == "resolve" else flow.attest)(user, data["op_id"], data["note"])

    def _replacement(self, user, route, data, ip):
        require(user, "admin")
        flow = self.service.replacement
        if route == "replacements":
            fields(data, ())
            return flow.listing()
        if route == "replacement_jobs":
            fields(data, ())
            return flow.jobs.active()
        if route == "replacement_job":
            fields(data, ["job_id"])
            return flow.jobs.get(data["job_id"])
        if route == "veip_diagnosis":
            fields(data, ["op_id"])
            return flow.diagnose(user, data["op_id"])
        if route == "veip_recover":
            fields(data, ["op_id", "serial", "commands_hash", "password", "accept_reboot"])
            return flow.start_recover(user, data, ip)
        if route == "onu_live":
            fields(data, ["olt_id", "serial", "pon", "onu_id"])
            return flow.live(user, data)
        if route == "replace_start":
            fields(data, ["olt_id", "serial", "pon", "onu_id", "kind", "params", "source"])
            return flow.start_prepare(user, data)
        if route == "replace_run":
            fields(data, ["op_id", "serial", "commands_hash", "password"])
            return flow.start_run(user, data, ip)
        if route == "replace_resolve":
            fields(data, ["op_id", "note"])
            return flow.resolve(user, data["op_id"], data["note"])
        fields(data, ["op_id"])
        action = {"replacement": flow.get, "replace_verify": lambda i: flow.start_check(user, i),
                  "replace_cancel": lambda i: flow.cancel(user, i)}[route]
        return action(data["op_id"])

    def _process(self, user, method, route, data, ip="local"):
        svc = self.service
        actor = user["username"]
        if route == "overview":
            return svc.overview(user)
        if route in ("history", "available"):
            key = "serial" if route == "history" else "pon"
            fields(data, ("olt_id", key))
            oid = svc.lookup(data["olt_id"])["id"]
            if route == "history":
                return svc.inventory.history(oid, data[key])
            return {"ids": svc.inventory.available(oid, data[key])}
        if route == "rx":
            fields(data, ("olt_id", "serial", "period"))
            return svc.inventory.rx_series(svc.lookup(data["olt_id"])["id"], data["serial"], data["period"])
        if route == "simulate":
            return svc.simulate(user, data, reserve=True)
        if route in ("options", "operations", "operation", "draft", "approve", "run_simulation", "check",
                     "cancel", "resolve", "attest"):
            return self._provisioning(user, route, data, ip)
        if route.startswith(("replace", "veip_")) or route == "onu_live":
            return self._replacement(user, route, data, ip)
        if route == "discover":
            fields(data, ["olt_id"])
            return svc.discover(user, data["olt_id"])
        if route == "sync":
            require(user, "operator", "admin")
            fields(data, ["olt_id"])
            if svc.simulated:
                raise PermissionError
            svc.scheduler.request(svc.lookup(data["olt_id"])["id"], actor)
            return {"message": "Sincronização iniciada."}
        require(user, "admin")
        if route == "olts":
            return svc.save(user, data)
        if route == "audit":
            return svc.db.audits()
        if route == "storage":
            return svc.inventory.storage()
        if route == "users":
            if method == "GET":
                return svc.auth.users()
            fields(data, ["username", "password", "role"])
            svc.auth.create(data["username"], data["password"], data["role"], actor=actor)
            return {"message": "Usuário criado."}
        if route == "disable":
            fields(data, ["username"])
            svc.auth.disable(data["username"], actor=actor)
            return {"message": "Conta desativada."}
        raise PermissionError
