"""Private HTTPS server with ephemeral fixtures. Invoked by browser.cjs only."""
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path

import uvicorn
from premium import settings
from premium.bootstrap import certificate
from premium.web import application
from tests.helpers import laboratory, maintenance_lab


def main():
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        path = Path(tmp)
        settings.BACKUPS = path / "backups"
        certificate(path)
        svc = laboratory()
        svc.auth.create("browser", sys.stdin.readline().strip(), "admin")
        maintenance_lab(svc)

        def releases():  # faz o papel do comando `python -m premium release` no servidor
            for line in sys.stdin:
                svc.replacement.release(*line.split())
                print("released", flush=True)

        threading.Thread(target=releases, daemon=True).start()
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
