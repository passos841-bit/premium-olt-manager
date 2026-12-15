"""premium-olt-mcp. JSON-RPC over local stdio only. Never starts the collector."""
import json
import sys

from . import settings
from .db import Database
from .service import Service, PLAN_FIELDS, fields, require

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LISTS = {
    "list_cards": "cards", "list_gpon_ports": "ports", "list_authorized_onus": "onus",
    "list_unauthorized_onus": "pending", "list_onu_models": "models",
    "list_speed_profiles": "profiles", "list_vlans": "vlans",
}
DETAILS = {
    "get_onu_details": None,
    "get_onu_state": "admin state last_state omcc config updated_at",
    "get_onu_optical_power": "signal_class rx_dbm rx_at olt_rx olt_tx onu_rx onu_tx up_loss down_loss optical_at optical_stale",
    "get_onu_configuration": "model physical_model name description user_vlan vlan services upload download template config_at"
}
INTS = set("onu_id rack shelf slot vlan user_vlan".split())
INPUTS = {
    "list_olts": [], "get_olt_status": ["olt_id"], "get_sync_status": ["olt_id"],
    **{name: ["olt_id"] for name in LISTS},
    **{name: ["olt_id", "serial"] for name in DETAILS},
    "get_onu_rx_history": ["olt_id", "serial", "period"],
    "get_available_onu_ids": ["olt_id", "pon"], "simulate_provisioning": sorted(PLAN_FIELDS),
}


def schema(name):
    keys = INPUTS[name]
    return {
        "name": name,
        "description": ("Simula uma autorização validada, sem reserva nem execução."
                        if name == "simulate_provisioning"
                        else f"Consulta local do último inventário ({name}). Não provoca coleta."),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {"type": "object", "additionalProperties": False, "required": keys,
                        "properties": {k: {"type": "integer" if k in INTS else "string"} for k in keys}},
    }


def public_olt(olt):
    return {key: olt.get(key) for key in
            ("id", "name", "manufacturer", "model", "status", "last_sync", "last_attempt", "error", "enabled")}


class Server:
    def __init__(self, service, token):
        self.service, self.token = service, token
        self.initialized = False
        self.negotiated = False

    def call(self, user, name, args):
        require(user, "viewer", "operator")
        fields(args, INPUTS[name])
        if any(type(v) is not (int if k in INTS else str) for k, v in args.items()):
            raise ValueError
        inventory = self.service.inventory
        if name == "list_olts":
            return [public_olt(o) for o in inventory.olts()]
        oid = args["olt_id"]
        olt = public_olt(self.service.lookup(oid))
        if name == "get_olt_status":
            return olt
        if name == "get_sync_status":
            full = next(o for o in inventory.olts() if o["id"] == oid)
            return dict(olt, last_optical=full.get("last_optical"), interval=full["interval"],
                        optical_interval=full["optical_interval"],
                        progress=self.service.progress(full, inventory.snapshot(oid)["onus"]),
                        impact=inventory.impact(oid))
        if name == "get_onu_rx_history":
            return inventory.rx_series(oid, args["serial"], args["period"])
        if name == "get_available_onu_ids":
            return {"ids": inventory.available(oid, args["pon"])}
        if name == "simulate_provisioning":
            return self.service.simulate(user, args, reserve=False)
        snap = inventory.snapshot(oid)
        if name in LISTS:
            return {"olt": olt, "items": [r for r in snap[LISTS[name]] if r.get("present", True)]}
        if name in DETAILS:
            for onu in snap["onus"]:
                if onu["serial"] == args["serial"].upper():
                    keys = DETAILS[name]
                    if keys is None:
                        return onu
                    return {k: onu.get(k) for k in ("serial pon onu_id stale " + keys).split()}
            raise ValueError
        raise PermissionError

    def respond(self, req):
        header = {"jsonrpc": "2.0", "id": req.get("id") if isinstance(req, dict) else None}

        def error(code, msg):
            return dict(header, error={"code": code, "message": msg})

        if (not isinstance(req, dict) or req.get("jsonrpc") != "2.0"
                or not isinstance(req.get("method"), str)):
            return error(-32600, "Requisição inválida.")
        method, params = req["method"], req.get("params", {})
        if "id" not in req:
            if method == "notifications/initialized" and self.negotiated:
                self.initialized = True
            return None
        if not isinstance(params, dict):
            return error(-32602, "Parâmetros inválidos.")
        if method == "initialize":
            self.negotiated = True
            requested = params.get("protocolVersion")
            result = {"protocolVersion": requested if requested in VERSIONS else VERSIONS[0],
                      "serverInfo": {"name": "premium-olt-mcp", "version": "0.1.0"},
                      "capabilities": {"tools": {"listChanged": False}}}
        elif method == "ping":
            result = {}
        elif not self.initialized:
            return error(-32002, "Inicialização necessária.")
        else:
            user = self.service.auth.user(self.token)
            if not user or user["role"] not in ("operator", "viewer"):
                return error(-32001, "Sessão expirada ou acesso recusado.")
            allowed = [k for k in INPUTS if user["role"] == "operator" or k != "simulate_provisioning"]
            if method == "tools/list":
                result = {"tools": [schema(k) for k in allowed]}
            elif method == "tools/call":
                name = params.get("name")
                if name not in allowed:
                    return error(-32602, "Ferramenta não permitida.")
                try:
                    self.service.db.audit(user["username"], "mcp.read", name)
                    payload = self.call(user, name, params.get("arguments", {}))
                    result = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]}
                except (PermissionError, ValueError, TypeError):
                    result = {"isError": True, "content": [{"type": "text",
                              "text": "Consulta recusada. Confira os parâmetros e o estado do inventário."}]}
            else:
                return error(-32601, "Método desconhecido.")
        return dict(header, result=result)

    def serve(self, stdin, stdout):
        while line := stdin.readline(65537):
            if len(line) > 65536:
                break
            try:
                response = self.respond(json.loads(line))
            except (ValueError, RecursionError):
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON inválido."}}
            except Exception:
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": "Falha interna."}}
            if response is not None:
                print(json.dumps(response), file=stdout, flush=True)


def main():
    service = Service(Database(settings.database_url()))
    account = json.loads(settings.secret(settings.SECRETS / "mcp.json"))
    token = service.auth.login(account["username"], account["password"], "local-stdio")
    try:
        Server(service, token).serve(sys.stdin, sys.stdout)
    finally:
        service.auth.logout(token)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Não foi possível abrir ou concluir a sessão MCP local.")
