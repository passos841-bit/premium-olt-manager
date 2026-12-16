"""Read-only GPON observations and *local* simulation reservations."""

from __future__ import annotations

import json
import math
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

from . import retention
from .db import Conflict, Database, now_iso, safe_detail

_OLT_KEYS = set(
    "id name host ssh_port username fingerprint legacy timeout manufacturer model driver "
    "interval optical_interval enabled rx_limit delta_limit optical_class max_onus".split()
)
_IDENTITY = ("host", "ssh_port", "username", "driver", "manufacturer", "model", "fingerprint", "legacy")
_CATALOG = {
    "cards": "rack shelf slot configured actual ports status",
    "ports": "rack pon admin",
    "models": "name",
    "profiles": "name direction type fbw abw mbw sir pir cbs pbs",
    "vlans": "vlan configured used",
    "pending": "pon serial rack",
}
_ONU_KEYS = (
    "rack pon onu_id serial model physical_model name description user_vlan vlan upload "
    "download template admin state omcc config olt_rx olt_tx onu_rx onu_tx up_loss down_loss "
    "optical_at rx_dbm"
)
_OPTICAL = "onu_rx onu_tx olt_rx olt_tx up_loss down_loss".split()
_STATES = {"working", "LOS", "DyingGasp", "offline", "unknown"}
_MESSAGES = {
    "LOS": ("critical", "Perda de sinal óptico."),
    "DyingGasp": ("warning", "Indicação de desligamento ou perda de alimentação."),
    "offline": ("warning", "ONU fora de operação na GPON."),
    "communication": ("critical", "Falha de comunicação com a OLT."),
    "collection": ("warning", "Falha de coleta. Disponibilidade da OLT desconhecida."),
    "optical_stale": ("warning", "Sem leitura de potência na última consulta desta ONU."),
    "signal": ("critical", "Potência recebida na ONU abaixo do limite configurado."),
    "degradation": ("warning", "Queda de potência recebida na ONU."),
}


def _encode(item):
    return json.dumps(item, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _only(record, keys):
    if not isinstance(record, dict):
        raise ValueError("Registro inválido.")
    allowed = keys.split() if isinstance(keys, str) else keys
    clean = {k: v for k, v in record.items() if k in allowed}
    if any(type(v) not in (str, int, float, bool, type(None)) for v in clean.values()):
        raise ValueError("Campos aninhados inesperados.")
    return clean


def _olt(tx, olt_id):
    row = tx.one("SELECT * FROM olts WHERE id=?", olt_id)
    if row is None:
        raise ValueError("OLT não cadastrada.")
    return row


def _summary(row):
    value = json.loads(row["settings"])
    status = row["status"]
    if status in ("online", "offline"):
        observed = datetime.fromisoformat(row["last_sync"] if status == "online" else row["last_attempt"])
        if datetime.now(timezone.utc) - observed > timedelta(seconds=2 * value["interval"]):
            status = "unknown"
    # Cadastros anteriores à separação dos ciclos não têm optical_interval.
    value.setdefault("optical_interval", max(1800, value["interval"]))
    return dict(value, status=status, cursor=row["next_cursor"], last_sync=row["last_sync"],
                last_attempt=row["last_attempt"], last_optical=row["last_optical"], error=row["error"])


def _validate_snapshot(snapshot):
    # A missing list cannot mean 'empty'. Reject the whole cycle before changing
    # the last complete collection. The driver checks prompt and row counts.
    if not isinstance(snapshot, dict) or snapshot.get("partial") or any(
        not isinstance(snapshot.get(k), list) for k in (*_CATALOG, "onus")
    ):
        raise ValueError("Coleta incompleta.")
    catalog = {k: [_only(r, fields) for r in snapshot[k]] for k, fields in _CATALOG.items()}
    ports = {r.get("pon") for r in catalog["ports"]}
    if not ports or None in ports or len(ports) != len(catalog["ports"]):
        raise ValueError("Portas GPON inválidas ou duplicadas.")
    onus = {}
    locations = set()
    for raw in snapshot["onus"]:
        onu = _only(raw, _ONU_KEYS)
        serial, pon, number = onu.get("serial"), onu.get("pon"), onu.get("onu_id")
        if (not isinstance(serial, str) or not serial or pon not in ports or type(number) is not int
                or number < 1 or onu.get("state") not in _STATES):
            raise ValueError("Identificação ou estado de ONU inválido.")
        if serial.upper() in onus or (pon, number) in locations:
            raise Conflict("Coleta com serial ou posição duplicada.")
        if any(onu.get(key) is not None and (
            type(onu[key]) not in (float, int) or not math.isfinite(onu[key])
        ) for key in _OPTICAL):
            raise ValueError("Potência inválida.")
        if "services" in raw:
            if not isinstance(raw["services"], list):
                raise ValueError("Lista de serviços inválida.")
            onu["services"] = [_only(s, "service_port user_vlan vlan") for s in raw["services"]]
        if onu.get("optical_at") is not None:
            try:
                stamp = datetime.fromisoformat(onu["optical_at"].replace("Z", "+00:00"))
                if not stamp.tzinfo:
                    raise ValueError
                onu["optical_at"] = stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
            except (AttributeError, ValueError, TypeError):
                raise ValueError("Horário de medição óptica inválido.") from None
        locations.add((pon, number))
        onu["serial"] = serial.upper()
        onus[serial.upper()] = onu
    pendings = set()
    for entry in catalog["pending"]:
        serial = entry.get("serial")
        if not isinstance(serial, str) or not serial or entry.get("pon") not in ports:
            raise ValueError("Identificação pendente inválida.")
        entry["serial"] = serial.upper()
        if entry["serial"] in pendings or entry["serial"] in onus:
            raise Conflict("Pendência duplicada ou ONU já presente na coleta.")
        pendings.add(entry["serial"])
    return catalog, onus


def _apply_usage(catalog, onus):
    # The collector reads service details on a rotating subset. Rebuild usage
    # from the latest service data, without counting user tags as network VLANs.
    entries = {v["vlan"]: v for v in catalog["vlans"]}
    for onu in onus:
        for service in [onu, *onu.get("services", [])]:
            for tag in ("user_vlan", "vlan"):
                value = service.get(tag)
                if value is not None and (type(value) is not int or not 1 <= value <= 4094):
                    raise ValueError("VLAN inválida na coleta.")
            vlan = service.get("vlan")
            if vlan is not None:
                entries.setdefault(vlan, {"vlan": vlan, "configured": None})["used"] = True
    catalog["vlans"] = [entries[k] for k in sorted(entries)]


def _record(tx, olt_id, at, kind, **data):
    tx.execute("INSERT INTO history(event_id,olt_id,serial,at,kind,payload) VALUES(?,?,?,?,?,?)",
               uuid.uuid4().hex, olt_id, data.get("serial"), at, kind, _encode(data))


def signal_class(sample, limit):
    """normal, critical, not_queried (nunca consultada) ou unavailable (ONU sem sinal medível)."""
    state = sample.get("state")
    if state == "LOS":
        return "critical"
    if state != "working":
        return "unavailable"
    rx = sample.get("rx_dbm") if sample.get("rx_dbm") is not None else sample.get("onu_rx")
    if rx is None:
        return "not_queried"
    return "critical" if limit is not None and rx <= limit else "normal"


def _history(tx, olt_id, kind=None, serial=None, limit=200):
    clause, value = ("serial=?", serial) if serial else ("kind=?", kind)
    rows = tx.all("SELECT at,kind,payload FROM history WHERE olt_id=? AND " + clause +
                  " ORDER BY at DESC LIMIT ?", olt_id, value, limit)
    return [dict(json.loads(row["payload"]), at=row["at"], kind=row["kind"]) for row in rows]


class _Alarms:
    def __init__(self, tx, olt_id, at):
        self.tx, self.olt_id, self.at = tx, olt_id, at
        opened = tx.all("SELECT serial,kind,event_id FROM alarms WHERE olt_id=? AND resolved_at IS NULL",
                        olt_id)
        self.opened = {(row["serial"], row["kind"]): row["event_id"] for row in opened}

    def set(self, kind, active, serial=None, pon=None):
        event_id = self.opened.get((serial, kind))
        if active and not event_id:
            severity, message = _MESSAGES[kind]
            self.tx.execute(
                "INSERT INTO alarms(event_id,olt_id,serial,pon,kind,at,severity,message) "
                "VALUES(?,?,?,?,?,?,?,?)", uuid.uuid4().hex, self.olt_id, serial, pon, kind,
                self.at, severity, message,
            )
        elif not active and event_id:
            self.tx.execute("UPDATE alarms SET resolved_at=? WHERE event_id=?", self.at, event_id)


def _observe(tx, olt, at, alarms, previous, new):
    serial, pon, state = new["serial"], new["pon"], new["state"]
    # Never transfer VLANs, customer or optical data to a new physical position.
    if (previous.get("pon"), previous.get("onu_id")) != (pon, new["onu_id"]):
        previous = {}
    # Optical fields and their timestamp are a unit. Empty or missing power
    # data must never erase the last known reading or advance its timestamp.
    current = dict(previous, updated_at=at)
    current.update((k, v) for k, v in new.items() if k not in _OPTICAL and k != "optical_at")
    if state != "unknown":
        current["last_state"] = state
        for condition in ("LOS", "DyingGasp", "offline"):
            alarms.set(condition, state == condition, serial, pon)
    if state != previous.get("state"):
        _record(tx, olt["id"], at, "state", serial=serial, pon=pon, state=state)
        retention.state_event(tx, olt["id"], serial, pon, at, previous.get("state"), state)

    if "services" in new:
        current["config_at"] = at
    polled = "services" in new or "optical_at" in new or any(k in new for k in _OPTICAL)
    if state != "working" or polled:
        # A skipped turn in the rotating batch is normal. A missed reading on
        # the ONU's own turn leaves an explicitly stale, last-known sample.
        current["optical_stale"] = state != "working" or new.get("onu_rx") is None
        if state == "working":
            alarms.set("optical_stale", current["optical_stale"], serial, pon)
    if any(new.get(k) is not None for k in _OPTICAL) and (
        not new.get("optical_at") or new["optical_at"] != previous.get("optical_at")
    ):
        # One optical sample is atomic, never mix directions across times.
        sample = {key: new.get(key) for key in _OPTICAL}
        measured = new.get("optical_at") or at
        current.update(sample, optical_at=measured)
        _record(tx, olt["id"], measured, "optical", serial=serial, pon=pon, **sample)
        rx, rx_at = sample["onu_rx"], measured
    elif new.get("rx_dbm") is not None:
        # Rx em lote (um comando por porta). Só a potência recebida, nunca
        # mistura os demais campos da amostra óptica atômica.
        rx, rx_at = new["rx_dbm"], at
    else:
        rx = rx_at = None
    if rx is not None:
        prior = previous.get("rx_dbm", previous.get("onu_rx"))
        current.update(rx_dbm=rx, rx_at=rx_at)
        limit, delta = olt.get("rx_limit"), olt.get("delta_limit")
        # Uma amostra por ONU e ciclo. A leitura individual tem prioridade sobre a do lote.
        retention.sample(tx, olt["id"], serial, rx_at, rx, "detail" if rx_at != at else "batch")
        retention.power_events(tx, olt["id"], serial, pon, rx_at, rx, prior, limit, delta)
        if limit is not None:
            alarms.set("signal", rx <= limit, serial, pon)
        if prior is not None and delta is not None:
            alarms.set("degradation", prior - rx >= delta, serial, pon)
    return current


def _track_pending(tx, olt_id, pending, at):
    """Primeira e última vez em que cada ONU não autorizada foi vista."""
    for item in pending:
        tx.execute("INSERT INTO pending_seen(olt_id,serial,pon,first_seen,last_seen) VALUES(?,?,?,?,?) "
                   "ON CONFLICT(olt_id,serial) DO UPDATE SET pon=excluded.pon,last_seen=excluded.last_seen",
                   olt_id, item["serial"], item["pon"], at, at)
    cutoff = (datetime.fromisoformat(at) - timedelta(days=90)).isoformat(timespec="microseconds")
    tx.execute("DELETE FROM pending_seen WHERE olt_id=? AND last_seen<?", olt_id, cutoff)


def _free(tx, row, pon):
    olt = _summary(row)
    ports = json.loads(row["catalog"]).get("ports", [])
    if olt["status"] != "online" or not any(
        p["pon"] == pon and p.get("admin") == "enabled" for p in ports
    ):
        return []
    occupied = tx.all(
        "SELECT onu_id FROM onus WHERE olt_id=? AND pon=? UNION "
        "SELECT onu_id FROM reservations WHERE olt_id=? AND pon=? AND expires_at>? UNION "
        "SELECT onu_id FROM provision_ops WHERE olt_id=? AND pon=? AND state IN ('executing','partial','uncertain') UNION "
        "SELECT onu_id FROM maint_ops WHERE olt_id=? AND pon=? "
        "AND state IN ('preview','approved','executing','partial','uncertain','recovery')",
        olt["id"], pon, olt["id"], pon, int(time.time()), olt["id"], pon, olt["id"], pon,
    )
    used = {o["onu_id"] for o in occupied}
    return [i for i in range(1, olt["max_onus"] + 1) if i not in used]


class Inventory:
    def __init__(self, db: Database):
        self.db = db

    def save_olt(self, olt, *, actor=None):
        settings = _only(olt, _OLT_KEYS)
        olt_id = settings.get("id")
        if not isinstance(olt_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", olt_id):
            raise ValueError("Identificador de OLT inválido.")
        if any(type(settings.get(k)) is not int or settings[k] <= 0 for k in ("interval", "max_onus")):
            raise ValueError("Intervalo e capacidade da OLT são obrigatórios.")
        with self.db.transaction(write=True) as tx:
            tx.lock("inventory")
            for row in tx.all("SELECT id,settings FROM olts"):
                original = json.loads(row["settings"])
                if row["id"] != olt_id:
                    if (settings.get("host") and settings["host"] == original.get("host")
                            and settings.get("ssh_port") == original.get("ssh_port")):
                        raise Conflict("Endereço de gerenciamento já cadastrado.")
                    continue
                if any(original.get(k) != settings.get(k) for k in _IDENTITY):
                    raise Conflict("Identidade de OLT não pode ser substituída.")
                if original.get("enabled") != settings.get("enabled"):
                    tx.execute("UPDATE olts SET status='unknown',next_cursor=0 WHERE id=?", olt_id)
            tx.execute(
                "INSERT INTO olts(id,settings) VALUES(?,?) ON CONFLICT(id) DO UPDATE "
                "SET settings=excluded.settings", olt_id, _encode(settings),
            )
            if actor is not None:
                tx.audit(actor, "olt.save", f'{olt_id} enabled={settings["enabled"]}')

    def olts(self):
        with self.db.transaction() as tx:
            return [_summary(row) for row in tx.all("SELECT * FROM olts ORDER BY id")]

    def snapshot(self, olt_id):
        with self.db.transaction() as tx:
            olt = _olt(tx, olt_id)
            limit = _summary(olt).get("rx_limit")
            stale = _summary(olt)["status"] != "online"
            catalog = {k: [] for k in _CATALOG}
            catalog.update(json.loads(olt["catalog"]))
            onus = []
            for row in tx.all("SELECT seen,sample FROM onus WHERE olt_id=? ORDER BY pon,onu_id",
                              olt_id):
                sample = json.loads(row["sample"])
                sample["stale"] = stale or not row["seen"]
                sample["present"] = bool(row["seen"])
                if sample["stale"]:
                    sample["state"] = "unknown"
                    sample["optical_stale"] = True
                sample["signal_class"] = signal_class(sample, limit)
                onus.append(sample)
            history = []
            for kind in ("availability", "state", "optical"):
                history.extend(_history(tx, olt_id, kind=kind))
            history.sort(key=lambda h: h["at"], reverse=True)
            query = ("SELECT at,kind,pon,serial,message,severity,resolved_at FROM alarms "
                     "WHERE olt_id=? AND resolved_at ")
            alarms = tx.all(query + "IS NULL ORDER BY at DESC", olt_id)
            alarms += tx.all(query + "IS NOT NULL ORDER BY at DESC LIMIT 200", olt_id)
            seen = {r["serial"]: r for r in tx.all("SELECT * FROM pending_seen WHERE olt_id=?", olt_id)}
            for entry in catalog["pending"]:
                entry["stale"] = stale
                shelf, slot, port = (int(part) for part in entry["pon"].split("/"))
                first = seen.get(entry["serial"], {})
                entry.update(shelf=shelf, slot=slot, port=port, first_seen=first.get("first_seen"),
                             last_seen=first.get("last_seen"),
                             registered=bool(tx.one("SELECT 1 AS x FROM onus WHERE serial=? AND seen=1",
                                                    entry["serial"])))
            return dict(catalog, onus=onus, history=history, alarms=alarms)

    def history(self, olt_id, serial):
        with self.db.transaction() as tx:
            _olt(tx, olt_id)
            return _history(tx, olt_id, serial=serial.upper(), limit=1000)

    def merge(self, olt_id, snapshot, cursor=0, optical=True):
        catalog, incoming = _validate_snapshot(snapshot)
        with self.db.transaction(write=True) as tx:
            tx.lock("inventory")
            at = now_iso()
            olt = _summary(_olt(tx, olt_id))
            alarms = _Alarms(tx, olt_id, at)
            alarms.set("communication", False)
            alarms.set("collection", False)
            old = {r["serial"]: json.loads(r["sample"]) for r in
                   tx.all("SELECT serial,sample FROM onus WHERE olt_id=?", olt_id)}
            _track_pending(tx, olt_id, catalog.get("pending", []), at)
            # A complete read updates presence. Retain absent serials for
            # reconciliation. A failed read never enters this transaction.
            tx.execute("UPDATE onus SET seen=0 WHERE olt_id=? AND seen=1", olt_id)
            merged = []
            for serial, data in incoming.items():
                current = _observe(tx, olt, at, alarms, old.get(serial, {}), data)
                merged.append(current)
                tx.execute(
                    "INSERT INTO onus(olt_id,serial,pon,onu_id,seen,sample) VALUES(?,?,?,?,1,?) "
                    "ON CONFLICT(olt_id,serial) DO UPDATE SET pon=excluded.pon,onu_id=excluded.onu_id,"
                    "seen=1,sample=excluded.sample",
                    olt_id, serial, data["pon"], data["onu_id"], _encode(current),
                )
            _apply_usage(catalog, merged)
            _record(tx, olt_id, at, "availability", state="online",
                    online=sum(onu["state"] == "working" for onu in merged), total=len(merged))
            if optical:
                tx.execute(
                    "UPDATE olts SET status='online',last_sync=?,last_attempt=?,error=NULL,"
                    "next_cursor=?,last_optical=?,catalog=? WHERE id=?",
                    at, at, cursor, at, _encode(catalog), olt_id,
                )
            else:
                # Ciclo de estado: não avança o rodízio nem a marca do ciclo óptico.
                tx.execute(
                    "UPDATE olts SET status='online',last_sync=?,last_attempt=?,error=NULL,"
                    "catalog=? WHERE id=?", at, at, _encode(catalog), olt_id,
                )

    def patch(self, olt_id, serial, present=None, **values):
        """Reflete na ficha de UMA ONU o que uma operação ou consulta acabou de ler."""
        with self.db.transaction(write=True) as tx:
            tx.lock("inventory")
            row = tx.one("SELECT seen,sample FROM onus WHERE olt_id=? AND serial=?", olt_id, serial)
            if not row:
                return
            sample = json.loads(row["sample"])
            sample.update(values, updated_at=now_iso())
            seen = row["seen"] if present is None else int(present)
            tx.execute("UPDATE onus SET seen=?,sample=? WHERE olt_id=? AND serial=?",
                       seen, _encode(sample), olt_id, serial)

    def purge(self, olt_id, serial):
        """Exclusão definitiva: a ONU deixa de ser conhecida e pode ser autorizada como nova."""
        with self.db.transaction(write=True) as tx:
            tx.lock("provision")
            tx.lock("inventory")
            tx.execute("DELETE FROM onus WHERE olt_id=? AND serial=?", olt_id, serial)
            tx.execute("DELETE FROM reservations WHERE olt_id=? AND serial=?", olt_id, serial)
            tx.execute("UPDATE provision_ops SET state='resolved',updated_at=? WHERE olt_id=? AND serial=? "
                       "AND state='authorized'", now_iso(), olt_id, serial)

    def register(self, olt_id, sample):
        """Uma HGU recém-confirmada entra na lista de autorizadas sem esperar a coleta."""
        with self.db.transaction(write=True) as tx:
            tx.lock("inventory")
            tx.execute("UPDATE onus SET seen=0 WHERE olt_id=? AND pon=? AND onu_id=? AND serial<>?",
                       olt_id, sample["pon"], sample["onu_id"], sample["serial"])
            tx.execute("INSERT INTO onus(olt_id,serial,pon,onu_id,seen,sample) VALUES(?,?,?,?,1,?) "
                       "ON CONFLICT(olt_id,serial) DO UPDATE SET pon=excluded.pon,onu_id=excluded.onu_id,"
                       "seen=1,sample=excluded.sample", olt_id, sample["serial"], sample["pon"], sample["onu_id"],
                       _encode(dict(sample, updated_at=now_iso(), config_at=now_iso())))

    def update_pending(self, olt_id, pending):
        """Resultado da busca avulsa: troca só as pendências, sem tocar em estados nem no rodízio."""
        with self.db.transaction(write=True) as tx:
            tx.lock("inventory")
            row = _olt(tx, olt_id)
            catalog = json.loads(row["catalog"])
            racks = {p["pon"]: p["rack"] for p in catalog.get("ports", [])}
            if any(item["pon"] not in racks for item in pending):
                raise Conflict("Pendência em porta fora do inventário. Sincronize a OLT.")
            catalog["pending"] = [dict(pon=i["pon"], serial=i["serial"], rack=racks[i["pon"]]) for i in pending]
            tx.execute("UPDATE olts SET catalog=? WHERE id=?", _encode(catalog), olt_id)
            _track_pending(tx, olt_id, catalog["pending"], now_iso())

    def rx_series(self, olt_id, serial, period):
        with self.db.transaction() as tx:
            olt = _summary(_olt(tx, olt_id))
        return dict(retention.series(self.db, olt_id, serial, period, olt["optical_interval"]),
                    rx_limit=olt.get("rx_limit"))

    def maintain(self):
        return retention.maintain(self.db)

    def storage(self, olt_id=None):
        olts = self.olts()
        olt = next((o for o in olts if o["id"] == olt_id), olts[0] if olts else None)
        total = sum(len(self.snapshot(o["id"])["onus"]) for o in olts)
        return retention.storage(self.db, total or None, olt["optical_interval"] if olt else 1800)

    def record_run(self, olt_id, kind, seconds, commands, onus, ok):
        """Duração e número de comandos de cada ciclo, para medir o impacto na OLT."""
        if kind not in ("state", "optical"):
            raise ValueError("Tipo de ciclo inválido.")
        at = now_iso()
        cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="microseconds")
        with self.db.transaction(write=True) as tx:
            _olt(tx, olt_id)
            tx.execute("INSERT INTO runs(run_id,olt_id,at,kind,seconds,commands,onus,ok) VALUES(?,?,?,?,?,?,?,?)",
                       uuid.uuid4().hex, olt_id, at, kind, float(seconds), int(commands), int(onus), int(bool(ok)))
            tx.execute("DELETE FROM runs WHERE olt_id=? AND at<?", olt_id, cutoff)

    def impact(self, olt_id):
        """Resumo das últimas 24 h por tipo de ciclo. O tempo de sessão sobre 24 h é a ocupação da OLT."""
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="microseconds")
        with self.db.transaction() as tx:
            rows = tx.all("SELECT at,kind,seconds,commands,onus,ok FROM runs WHERE olt_id=? AND at>=? "
                          "ORDER BY at", olt_id, since)
        result = {}
        for kind in ("state", "optical"):
            ok = [r for r in rows if r["kind"] == kind and r["ok"]]
            result[kind] = dict(
                runs=len(ok), failed=sum(1 for r in rows if r["kind"] == kind and not r["ok"]),
                avg_seconds=round(sum(r["seconds"] for r in ok) / len(ok), 1) if ok else None,
                max_seconds=round(max((r["seconds"] for r in ok), default=0), 1) if ok else None,
                avg_commands=round(sum(r["commands"] for r in ok) / len(ok)) if ok else None,
                last_at=ok[-1]["at"] if ok else None)
        busy = sum(r["seconds"] for r in rows)
        result["busy_percent"] = round(busy / 86400 * 100, 2)
        return result

    def failure(self, olt_id, error, *, offline=False, at=None):
        with self.db.transaction(write=True) as tx:
            tx.lock("inventory")
            current = _olt(tx, olt_id)
            at = at or now_iso()
            if current["last_attempt"] and current["last_attempt"] >= at:
                return  # A successful newer collection supersedes queued failures.
            state = "offline" if offline else "unknown"
            tx.execute("UPDATE olts SET status=?,last_attempt=?,error=? WHERE id=?",
                       state, at, safe_detail(error), olt_id)
            _record(tx, olt_id, at, "availability", state=state, online=None, total=None)
            _Alarms(tx, olt_id, at).set("communication" if offline else "collection", True)

    def reserve(self, olt_id, pon, onu_id, serial, actor):
        if not isinstance(serial, str) or type(onu_id) is not int:
            raise ValueError("Serial ou posição inválida.")
        serial = serial.upper()
        with self.db.transaction(write=True) as tx:
            # One transaction checks physical observations, requests and expiry.
            # The same lock is held when importing a new inventory.
            tx.lock("inventory")
            row = _olt(tx, olt_id)
            if tx.one("SELECT serial FROM onus WHERE serial=?", serial):
                raise Conflict("Serial já cadastrado.")
            pending = json.loads(row["catalog"]).get("pending", [])
            if not any(o["serial"] == serial and o["pon"] == pon for o in pending):
                raise Conflict("ONU sem pendência nesta porta.")
            now = int(time.time())
            tx.execute("DELETE FROM reservations WHERE expires_at<=?", now)
            tx.execute("DELETE FROM reservations WHERE olt_id=? AND pon=? AND onu_id=? "
                       "AND serial=? AND actor=?", olt_id, pon, onu_id, serial, actor)
            if (onu_id not in _free(tx, row, pon)
                    or tx.one("SELECT serial FROM reservations WHERE serial=?", serial)):
                raise Conflict("Coleta desatualizada, porta indisponível, ID ou serial ocupado.")
            tx.execute("INSERT INTO reservations VALUES(?,?,?,?,?,?)",
                       olt_id, pon, onu_id, serial, actor, now + 300)
            tx.audit(actor, "simulation.reserve", f"{olt_id} {pon}:{onu_id}")

    def available(self, olt_id, pon):
        with self.db.transaction() as tx:
            return _free(tx, _olt(tx, olt_id), pon)
