"""Histórico de potência Rx com retenção em três níveis e eventos preservados por 365 dias.

Bruto 7 dias, hora 90 dias, dia 365 dias, eventos 365 dias. Tudo em UTC. Instantes são
texto ISO 8601: o prefixo `YYYY-MM-DDTHH` identifica a hora e `YYYY-MM-DD` o dia, então
a consolidação usa só SQL padrão e funciona igual no SQLite e no PostgreSQL."""
import json
import uuid
from datetime import datetime, timedelta, timezone

from .db import now_iso

RAW_DAYS, HOURLY_DAYS, DAILY_DAYS, EVENT_DAYS = 7, 90, 365, 365
PERIODS = {  # período -> (janela, resolução)
    "24h": (timedelta(hours=24), "raw"), "7d": (timedelta(days=7), "raw"),
    "30d": (timedelta(days=30), "hour"), "90d": (timedelta(days=90), "6h"),
    "1y": (timedelta(days=365), "day"),
}
KINDS = ("los", "dying_gasp", "offline", "recovery", "critical", "critical_recovered", "change")
OUTAGE = {"LOS": "los", "DyingGasp": "dying_gasp", "offline": "offline"}
TABLES = ("rx_samples", "rx_hourly", "rx_daily", "rx_events", "history", "alarms", "runs")
# Bytes por linha usados só na estimativa quando a tabela ainda está vazia.
DEFAULT_ROW_BYTES = {"rx_samples": 150, "rx_hourly": 140, "rx_daily": 130, "rx_events": 190}


def _utc(value=None):
    return value or datetime.now(timezone.utc)


def hour_key(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")


def day_key(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d")


def _prev_hour(key):
    return hour_key(datetime.strptime(key, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc) - timedelta(hours=1))


def _parse(text):
    return datetime.fromisoformat(text).astimezone(timezone.utc)


# --- gravação (dentro da transação do ciclo) ---------------------------------

def sample(tx, olt_id, serial, at, rx, source):
    """Uma amostra por ONU e instante. Repetir o mesmo ciclo não duplica."""
    tx.execute("INSERT INTO rx_samples(olt_id,serial,at,rx,source) VALUES(?,?,?,?,?) "
               "ON CONFLICT(olt_id,serial,at) DO NOTHING", olt_id, serial, at, float(rx), source)


def event(tx, olt_id, serial, pon, at, kind, rx=None, prev=None):
    if kind not in KINDS:
        raise ValueError("Tipo de evento inválido.")
    tx.execute("INSERT INTO rx_events(event_id,olt_id,serial,pon,at,kind,rx,prev) VALUES(?,?,?,?,?,?,?,?)",
               uuid.uuid4().hex, olt_id, serial, pon, at, kind,
               None if rx is None else float(rx), None if prev is None else float(prev))


def state_event(tx, olt_id, serial, pon, at, before, after):
    """LOS, DyingGasp ou offline ao começar e recuperação ao voltar a working."""
    if after == before:
        return
    if after in OUTAGE:
        event(tx, olt_id, serial, pon, at, OUTAGE[after])
    elif after == "working" and before in OUTAGE:
        event(tx, olt_id, serial, pon, at, "recovery")


def power_events(tx, olt_id, serial, pon, at, rx, prior, limit, delta):
    """Sinal crítico, recuperação do sinal e mudança relevante em relação à leitura anterior."""
    if limit is not None:
        was = prior is not None and prior <= limit
        now = rx <= limit
        if now and not was:
            event(tx, olt_id, serial, pon, at, "critical", rx, prior)
        elif was and not now:
            event(tx, olt_id, serial, pon, at, "critical_recovered", rx, prior)
    if prior is not None and delta is not None and abs(rx - prior) >= delta:
        event(tx, olt_id, serial, pon, at, "change", rx, prior)


# --- consolidação e limpeza ---------------------------------------------------

def _mark(tx, name, detail):
    tx.execute("INSERT INTO maintenance(name,at,detail) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE "
               "SET at=excluded.at,detail=excluded.detail", name, now_iso(), detail)


def _marker(tx, name):
    row = tx.one("SELECT detail FROM maintenance WHERE name=?", name)
    return row["detail"] if row else None


def consolidate(db, now=None):
    """Bruto -> horas completas e horas -> dias completos. Idempotente."""
    now = _utc(now)
    this_hour, today = hour_key(now), day_key(now)
    done = {"hourly": 0, "daily": 0}
    with db.transaction(write=True) as tx:
        tx.lock("retention")
        start = _marker(tx, "rx_hourly_through")
        _marker_exists = start is not None
        if start is None:
            first = tx.one("SELECT MIN(at) AS at FROM rx_samples")["at"]
            start = hour_key(_parse(first)) if first else None
        if start and start < this_hour:
            # Reler a hora anterior à marca cobre amostras medidas pouco antes da virada. Não há
            # limite inferior: bruto antigo ainda não consolidado (backfill, parada longa) é
            # agregado antes de a limpeza poder removê-lo.
            start = _prev_hour(start) if _marker_exists else start
            tx.execute(
                "INSERT INTO rx_hourly(olt_id,serial,hour,n,rx_avg,rx_min,rx_max) "
                "SELECT olt_id,serial,substr(at,1,13),COUNT(*),AVG(rx),MIN(rx),MAX(rx) FROM rx_samples "
                "WHERE at>=? AND at<? GROUP BY olt_id,serial,substr(at,1,13) "
                "ON CONFLICT(olt_id,serial,hour) DO UPDATE SET n=excluded.n,rx_avg=excluded.rx_avg,"
                "rx_min=excluded.rx_min,rx_max=excluded.rx_max", start, this_hour)
            done["hourly"] = tx.one("SELECT COUNT(*) AS n FROM rx_hourly WHERE hour>=? AND hour<?",
                                    start, this_hour)["n"]
            _mark(tx, "rx_hourly_through", this_hour)
        start = _marker(tx, "rx_daily_through")
        if start is None:
            first = tx.one("SELECT MIN(hour) AS h FROM rx_hourly")["h"]
            start = first[:10] if first else None
        if start and start < today:
            tx.execute(
                "INSERT INTO rx_daily(olt_id,serial,day,n,rx_avg,rx_min,rx_max) "
                "SELECT olt_id,serial,substr(hour,1,10),SUM(n),SUM(rx_avg*n)/SUM(n),MIN(rx_min),MAX(rx_max) "
                "FROM rx_hourly WHERE hour>=? AND hour<? GROUP BY olt_id,serial,substr(hour,1,10) "
                "ON CONFLICT(olt_id,serial,day) DO UPDATE SET n=excluded.n,rx_avg=excluded.rx_avg,"
                "rx_min=excluded.rx_min,rx_max=excluded.rx_max", start, today)
            done["daily"] = tx.one("SELECT COUNT(*) AS n FROM rx_daily WHERE day>=? AND day<?",
                                   start, today)["n"]
            _mark(tx, "rx_daily_through", today)
    return done


def purge(db, now=None):
    """Remove o que passou da retenção. O bruto só sai depois de consolidado."""
    now = _utc(now)
    iso = lambda days: (now - timedelta(days=days)).isoformat(timespec="microseconds")
    removed = {}
    with db.transaction(write=True) as tx:
        tx.lock("retention")
        through = _marker(tx, "rx_hourly_through")
        raw_cut = hour_key(now - timedelta(days=RAW_DAYS))
        if through is not None:
            raw_cut = min(raw_cut, _prev_hour(through))  # horas ainda não consolidadas ficam
        elif tx.one("SELECT 1 AS x FROM rx_samples LIMIT 1"):
            raw_cut = ""  # nada consolidado ainda: não apagar
        for table, column, cut in (
                ("rx_samples", "at", raw_cut),
                ("rx_hourly", "hour", hour_key(now - timedelta(days=HOURLY_DAYS))[:10]),
                ("rx_daily", "day", day_key(now - timedelta(days=DAILY_DAYS))),
                ("rx_events", "at", iso(EVENT_DAYS)),
                ("history", "at", iso(EVENT_DAYS))):
            removed[table] = tx.execute(f"DELETE FROM {table} WHERE {column}<?", cut).rowcount if cut else 0
        removed["alarms"] = tx.execute(
            "DELETE FROM alarms WHERE resolved_at IS NOT NULL AND resolved_at<?", iso(EVENT_DAYS)).rowcount
    return removed


# --- medição de crescimento -------------------------------------------------

def _size(tx, name):
    # Só o PostgreSQL informa o tamanho por tabela (tabela e índices). No SQLite de laboratório
    # fica sem valor e o crescimento é medido em linhas.
    if tx.postgres:
        return tx.one("SELECT pg_total_relation_size(?::regclass) AS b", name)["b"]
    return None


def record_storage(db, now=None):
    day = day_key(_utc(now))
    with db.transaction(write=True) as tx:
        for name in TABLES:
            rows = tx.one(f"SELECT COUNT(*) AS n FROM {name}")["n"]
            tx.execute("INSERT INTO storage_log(day,name,row_count,bytes) VALUES(?,?,?,?) "
                       "ON CONFLICT(day,name) DO UPDATE SET row_count=excluded.row_count,bytes=excluded.bytes",
                       day, name, rows, _size(tx, name))


def storage(db, onus=None, optical_interval=1800):
    """Tamanho atual por tabela, crescimento medido e estimativa do regime permanente."""
    with db.transaction() as tx:
        tables = {n: dict(rows=tx.one(f"SELECT COUNT(*) AS n FROM {n}")["n"], bytes=_size(tx, n)) for n in TABLES}
        log = tx.all("SELECT day,name,row_count,bytes FROM storage_log ORDER BY day")
        if tx.postgres:
            total = tx.one("SELECT pg_database_size(current_database()) AS b")["b"]
        else:
            total = tx.one("SELECT (SELECT page_count FROM pragma_page_count()) * "
                           "(SELECT page_size FROM pragma_page_size()) AS b")["b"]
    days = sorted({r["day"] for r in log})
    growth = None
    if len(days) >= 2:
        names = ("rx_samples", "rx_hourly", "rx_daily", "rx_events")
        tracked = lambda day, field: sum(r[field] or 0 for r in log if r["day"] == day and r["name"] in names)
        span = (datetime.fromisoformat(days[-1]) - datetime.fromisoformat(days[0])).days or 1
        per_day = (tracked(days[-1], "bytes") - tracked(days[0], "bytes")) / span
        rows_day = (tracked(days[-1], "row_count") - tracked(days[0], "row_count")) / span
        growth = dict(days_observed=len(days), bytes_per_day=round(per_day), bytes_per_month=round(per_day * 30),
                      rows_per_day=round(rows_day), rows_per_month=round(rows_day * 30))
    if onus:
        per = lambda n: (tables[n]["bytes"] / tables[n]["rows"]) if tables[n]["rows"] and tables[n]["bytes"] \
            else DEFAULT_ROW_BYTES[n]
        per_day_samples = onus * 86400 / optical_interval
        rows = dict(rx_samples=per_day_samples * RAW_DAYS, rx_hourly=onus * 24 * HOURLY_DAYS,
                    rx_daily=onus * DAILY_DAYS)
        # Cada nível cresce até encher a sua janela e depois fica estável (a limpeza remove o que entra).
        estimate = dict(rows={k: round(v) for k, v in rows.items()},
                        bytes_steady_state=round(sum(v * per(k) for k, v in rows.items())),
                        samples_per_day=round(per_day_samples),
                        bytes_per_day_until_full=dict(
                            rx_samples=round(per_day_samples * per("rx_samples")),  # estabiliza em 7 dias
                            rx_hourly=round(onus * 24 * per("rx_hourly")),           # estabiliza em 90 dias
                            rx_daily=round(onus * per("rx_daily"))))                 # estabiliza em 365 dias
    else:
        estimate = None
    return dict(database_bytes=total, tables=tables, growth=growth, estimate=estimate)


# --- consulta ---------------------------------------------------------------

def _bucket(points, seconds):
    out = {}
    for p in points:
        key = int(_parse(p["t"]).timestamp() // seconds) * seconds
        b = out.setdefault(key, dict(n=0, total=0.0, mn=p["min"], mx=p["max"]))
        b["n"] += p["n"]; b["total"] += p["avg"] * p["n"]
        b["mn"] = min(b["mn"], p["min"]); b["mx"] = max(b["mx"], p["max"])
    return [dict(t=datetime.fromtimestamp(k, timezone.utc).isoformat(timespec="seconds"), n=b["n"],
                 avg=round(b["total"] / b["n"], 3), min=b["mn"], max=b["mx"]) for k, b in sorted(out.items())]


def _round(rows):
    return [dict(t=r["t"], n=r["n"], avg=round(r["avg"], 3), min=round(r["min"], 3), max=round(r["max"], 3))
            for r in rows]


def series(db, olt_id, serial, period, optical_interval=1800, now=None):
    """Pontos do período e eventos. Ausência de pontos é ausência de leitura. Perda de sinal vem dos eventos."""
    if period not in PERIODS:
        raise ValueError("Período inválido.")
    window, resolution = PERIODS[period]
    now = _utc(now)
    since = now - window
    serial = serial.upper()
    with db.transaction() as tx:
        key = (olt_id, serial)
        through_hour = _marker(tx, "rx_hourly_through") or ""
        through_day = _marker(tx, "rx_daily_through") or ""
        if resolution == "raw":
            rows = tx.all("SELECT at AS t, rx FROM rx_samples WHERE olt_id=? AND serial=? AND at>=? ORDER BY at",
                          *key, since.isoformat(timespec="microseconds"))
            points = [dict(t=r["t"], n=1, avg=round(r["rx"], 3), min=round(r["rx"], 3), max=round(r["rx"], 3))
                      for r in rows]
        elif resolution in ("hour", "6h"):
            hourly = tx.all("SELECT hour||':00:00+00:00' AS t, n, rx_avg AS avg, rx_min AS min, rx_max AS max "
                            "FROM rx_hourly WHERE olt_id=? AND serial=? AND hour>=? ORDER BY hour",
                            *key, hour_key(since))
            # Horas ainda não consolidadas vêm do bruto, sem esperar a próxima manutenção.
            fresh = tx.all("SELECT substr(at,1,13)||':00:00+00:00' AS t, COUNT(*) AS n, AVG(rx) AS avg, "
                           "MIN(rx) AS min, MAX(rx) AS max FROM rx_samples WHERE olt_id=? AND serial=? AND at>=? "
                           "GROUP BY substr(at,1,13) ORDER BY 1", *key, max(through_hour, hour_key(since)))
            merged = {r["t"]: r for r in hourly}
            merged.update({r["t"]: r for r in fresh})
            points = _round([merged[k] for k in sorted(merged)])
            if resolution == "6h":
                points = _bucket(points, 6 * 3600)
        else:
            daily = tx.all("SELECT day||'T00:00:00+00:00' AS t, n, rx_avg AS avg, rx_min AS min, rx_max AS max "
                           "FROM rx_daily WHERE olt_id=? AND serial=? AND day>=? ORDER BY day",
                           *key, day_key(since))
            recent = tx.all("SELECT hour||':00:00+00:00' AS t, n, rx_avg AS avg, rx_min AS min, rx_max AS max "
                            "FROM rx_hourly WHERE olt_id=? AND serial=? AND hour>=? ORDER BY hour",
                            *key, max(through_day, day_key(since)))
            fresh = tx.all("SELECT substr(at,1,13)||':00:00+00:00' AS t, COUNT(*) AS n, AVG(rx) AS avg, "
                           "MIN(rx) AS min, MAX(rx) AS max FROM rx_samples WHERE olt_id=? AND serial=? AND at>=? "
                           "GROUP BY substr(at,1,13) ORDER BY 1", *key, max(through_hour, through_day))
            tail = {r["t"]: r for r in recent}
            tail.update({r["t"]: r for r in fresh})
            points = _round(daily) + _bucket(_round([tail[k] for k in sorted(tail)]), 86400)
        events = tx.all("SELECT at,kind,rx,prev FROM rx_events WHERE olt_id=? AND serial=? AND at>=? "
                        "ORDER BY at", *key, since.isoformat(timespec="microseconds"))
        # O evento que abriu uma interrupção anterior à janela ainda a explica.
        opener = tx.one("SELECT at,kind,rx,prev FROM rx_events WHERE olt_id=? AND serial=? AND at<? ORDER BY at DESC "
                        "LIMIT 1", *key, since.isoformat(timespec="microseconds"))
    intervals, open_ = [], None
    for e in ([opener] if opener and opener["kind"] in OUTAGE.values() else []) + events:
        if e["kind"] in ("los", "dying_gasp", "offline"):
            if open_:
                open_["to"] = e["at"]; intervals.append(open_)
            open_ = dict(kind=e["kind"], at=max(e["at"], since.isoformat(timespec="microseconds")), to=None)
        elif e["kind"] == "recovery" and open_:
            open_["to"] = e["at"]; intervals.append(open_); open_ = None
    if open_:
        intervals.append(open_)
    gap = {"raw": max(3 * optical_interval, 3600), "hour": 3 * 3600, "6h": 12 * 3600, "day": 3 * 86400}[resolution]
    return dict(period=period, resolution=resolution, since=since.isoformat(timespec="seconds"),
                until=now.isoformat(timespec="seconds"), points=points, events=events,
                outages=intervals, gap_seconds=gap)


# --- manutenção -------------------------------------------------------------

def backfill(db):
    """Importa uma vez o que já existia em history e nas ONUs. Não apaga nada."""
    with db.transaction(write=True) as tx:
        tx.lock("retention")
        if _marker(tx, "rx_backfill"):
            return dict(samples=0, events=0, done=True)
        samples = events = 0
        for row in tx.all("SELECT olt_id,serial,at,payload FROM history WHERE kind='optical' AND serial IS NOT NULL"):
            rx = json.loads(row["payload"]).get("onu_rx")
            if isinstance(rx, (int, float)):
                sample(tx, row["olt_id"], row["serial"], row["at"], rx, "detail"); samples += 1
        for row in tx.all("SELECT olt_id,serial,sample FROM onus"):
            data = json.loads(row["sample"])
            if isinstance(data.get("rx_dbm"), (int, float)) and data.get("rx_at"):
                sample(tx, row["olt_id"], row["serial"], data["rx_at"], data["rx_dbm"], "batch"); samples += 1
        previous = {}
        for row in tx.all("SELECT olt_id,serial,at,payload FROM history WHERE kind='state' AND serial IS NOT NULL "
                          "ORDER BY at"):
            data = json.loads(row["payload"])
            key = (row["olt_id"], row["serial"])
            before = previous.get(key)
            if data.get("state") != before and (data.get("state") in OUTAGE or (
                    data.get("state") == "working" and before in OUTAGE)):
                state_event(tx, row["olt_id"], row["serial"], data.get("pon"), row["at"], before, data["state"])
                events += 1
            previous[key] = data.get("state")
        _mark(tx, "rx_backfill", json.dumps(dict(samples=samples, events=events)))
    return dict(samples=samples, events=events, done=False)


def tune(db):
    """PostgreSQL: as tabelas de histórico recebem e perdem milhares de linhas por dia. Um autovacuum
    mais cedo evita inchaço. Aplicado uma vez. O SQLite não usa."""
    if not db.postgres:
        return False
    with db.transaction(write=True) as tx:
        tx.lock("retention")
        if _marker(tx, "pg_tuning"):
            return False
        for table in ("rx_samples", "rx_hourly", "rx_events"):
            tx.execute(f"ALTER TABLE {table} SET (autovacuum_vacuum_scale_factor=0.02, "
                       "autovacuum_vacuum_threshold=500, autovacuum_analyze_scale_factor=0.05)")
        _mark(tx, "pg_tuning", "autovacuum 2%")
    return True


def maintain(db, now=None):
    """Backfill único, consolidação, limpeza e registro do tamanho. Cada etapa em transação própria."""
    tune(db)
    result = dict(backfill=backfill(db))
    result["consolidated"] = consolidate(db, now)
    result["purged"] = purge(db, now)
    record_storage(db, now)
    with db.transaction(write=True) as tx:
        _mark(tx, "last_maintenance", json.dumps(dict(consolidated=result["consolidated"], purged=result["purged"])))
    return result
