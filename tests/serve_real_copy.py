"""Servidor HTTPS efêmero com uma CÓPIA local do inventário (JSON em REAL_SNAPSHOT).
Sem SSH, sem credenciais da OLT, sem acesso ao banco de produção. Só para browser_real.cjs."""
import json
import os
import socket
import sys
import tempfile
from pathlib import Path

import uvicorn
from premium import settings
from premium.bootstrap import certificate
from premium.db import Database
from premium.service import Service
from premium.web import application


def main():
    os.umask(0o077)
    data = json.loads(Path(os.environ["REAL_SNAPSHOT"]).read_text())
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        path = Path(tmp)
        settings.BACKUPS = path / "backups"
        certificate(path)
        svc = Service(Database(":memory:"), simulated=True)
        svc.initialize()
        svc.inventory.merge("amaro", dict(data, partial=False), cursor=0, optical=True)
        # merge() trata o detalhe óptico como leitura nova, e ele pode ser mais antigo que o Rx em
        # lote. A cópia precisa manter as amostras exatamente como estão no painel real.
        with svc.db.transaction(write=True) as tx:
            for onu in data["onus"]:
                sample = {k: v for k, v in onu.items() if k not in ("stale", "present", "signal_class")}
                tx.execute("UPDATE onus SET sample=? WHERE olt_id=? AND serial=?",
                           json.dumps(sample), "amaro", onu["serial"])
        svc.auth.create("browser", sys.stdin.readline().strip(), "admin")
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = uvicorn.Config(application(svc), host="127.0.0.1", port=port,
                                access_log=False, proxy_headers=False, log_level="warning",
                                ssl_keyfile=str(path / "localhost.key"),
                                ssl_certfile=str(path / "localhost.crt"))
        print(port, flush=True)
        uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
