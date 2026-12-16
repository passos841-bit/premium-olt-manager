"""Administrative tasks require local access. No secret in a command argument."""
import argparse
import getpass
import json
import os
import sys
import warnings
from pathlib import Path

from . import backup, settings
from .db import Conflict, Database, DatabaseError
from .service import Service


def prompt(label):
    if not sys.stdin.isatty():
        raise PermissionError("Use um terminal privado.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            value = getpass.getpass(label)
        except getpass.GetPassWarning:
            raise PermissionError("É necessário um terminal sem eco.") from None
    if not value or not value.isprintable() or len(value) > 256:
        raise ValueError("Valor inválido.")
    return value


def write_private(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as file:
        file.write(value + "\n")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="python -m premium")
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("init", "backup", "daily", "status", "compare", "validate", "maintain", "storage", "write-status"):
        sub.add_parser(action)
    sub.add_parser("admin").add_argument("username")
    sub.add_parser("verify").add_argument("folder", type=Path)
    sub.add_parser("release").add_argument("op_id")
    mark = sub.add_parser("fingerprint")
    mark.add_argument("file", type=Path)
    mark.add_argument("--compare", nargs=2, metavar=("PORTA", "ID"))
    restore = sub.add_parser("restore-local")
    restore.add_argument("folder", type=Path)
    restore.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.action == "verify":
        backup.verify(args.folder)
        print("Verificação concluída.")
        return
    if args.action == "restore-local":
        backup.restore_sqlite(args.folder, args.destination)
        print("Cópia restaurada com coleta desabilitada.")
        return
    if args.action == "daily":
        return backup.daily()
    svc = Service(Database(settings.database_url()))
    if args.action == "init":
        svc.initialize()
        print("Estrutura inicializada. Somente leitura.")
    elif args.action == "release":
        value = input("Digite o serial do equipamento para liberar: ").strip().upper()
        try:
            manual = svc.release(args.op_id, value)
        except (Conflict, ValueError) as exc:
            sys.exit(str(exc))
        print("Liberação de uso único criada: somente este equipamento, por 10 minutos. "
              "Com READ_ONLY=true a escrita na OLT real continua bloqueada.")
        print("\nGuarde o roteiro manual antes de executar:\n" + manual)
    elif args.action == "write-status":
        status = svc.write_status()
        print("Escrita:", f'HABILITADA até {status["until"]:%d/%m %H:%M} UTC' if status["open"] else "desabilitada")
        print(f'ONUs no inventário: {status["total"]} | autorizada presente: {status["authorized"]} | '
              f'aceitariam escrita agora: {status["permitted"]} | bloqueadas: {status["total"] - status["permitted"]}')
        if status["permitted"] > 1:
            sys.exit(3)
    elif args.action == "fingerprint":
        from . import fingerprint
        olt = svc.lookup("amaro")
        with svc.provisioning._reader(olt) as reader:
            now = fingerprint.take(reader.read("show running-config"))
        print(f'{len(now["registrations"])} cadastros e {len(now["blocks"])} blocos lidos.')
        if args.compare:
            result = fingerprint.compare(json.loads(args.file.read_text()), now, args.compare[0],
                                         int(args.compare[1]))
            print("Alterações no alvo:", result["target"] or "nenhuma")
            print("Alterações fora do alvo:", result["others"] or "nenhuma")
            if result["others"]:
                sys.exit(3)
        else:
            write_private(args.file, json.dumps(now))
            print("Impressão digital gravada.")
    elif args.action == "compare":
        from .reconcile import report
        try:
            print(json.dumps(report(svc), ensure_ascii=False, indent=2))
        except ValueError as exc:
            sys.exit(str(exc))
    elif args.action == "maintain":
        print(json.dumps(svc.inventory.maintain(), indent=2))
    elif args.action == "storage":
        print(json.dumps(svc.inventory.storage(), indent=2))
    elif args.action == "validate":
        from .validate import report
        olt = svc.lookup("amaro")
        print(json.dumps(report(svc.inventory.snapshot("amaro"), olt), ensure_ascii=False, indent=2))
    elif args.action == "status":
        for olt in svc.inventory.olts():
            snap = svc.inventory.snapshot(olt["id"])
            print(json.dumps(dict(id=olt["id"], enabled=olt["enabled"], status=olt["status"],
                                  last_sync=olt["last_sync"], last_known=len(snap["onus"]))))
    elif args.action == "admin":
        value = prompt("Senha local (14 a 128 caracteres): ")
        if not 14 <= len(value) <= 128:
            sys.exit("Senha recusada: use de 14 a 128 caracteres. Nada foi gravado.")
        if value != prompt("Confirme a senha: "):
            sys.exit("Senhas divergentes. Nada foi gravado.")
        svc.auth.create(args.username, value, "admin", actor="cli")
        print("Conta administrativa criada.")
    elif args.action == "backup":
        print(backup.create(svc.db))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, DatabaseError) as error:
        # Only the class name is shown; messages could carry sensitive values.
        sys.exit("Operação não concluída (" + type(error).__name__ + "). "
                 "Confira parâmetros, terminal, banco, destino e permissões.")
