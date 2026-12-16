"""CLI de mentira da C300 num terminal local, para o canal de escrita. Nenhum soquete é aberto.

O estado fica num arquivo, então uma nova sessão encontra o que a anterior deixou.
"""
import json
import sys
import time
from pathlib import Path

from premium.zte.simulator import UNSAVED, SimulatedChannel


def main():
    path = Path(sys.argv[1])
    saved = json.loads(path.read_text())
    olt = SimulatedChannel()
    olt.responses, olt.defaults = saved["responses"], saved["defaults"]
    olt.discovery_delay, olt.sync_delay = saved.get("delays", (0, 0))
    olt._hidden, olt._syncing, olt._new = saved.get("pending", (0, 0, ""))
    logout, closings = saved.get("logout", "unsaved"), saved.get("closings", [])
    olt.bind_needs_reboot, olt.rebooting = saved.get("veip", False), saved.get("rebooting", 0)
    olt._new = saved.get("pending", (0, 0, ""))[2]
    asked = saved.get("reboot_question", "Confirm to reboot? [yes/no]:")
    answers = saved.get("reboot_answers", [])
    changed = saved.get("changed", False)
    # Falhas pelo número do comando de configuração, contado entre sessões.
    faults = {int(k): v for k, v in saved["faults"].items()}
    received = saved["received"]

    def store():
        path.write_text(json.dumps(dict(
            responses=olt.responses, defaults=olt.defaults, faults=faults, received=received, logout=logout,
            closings=closings, changed=changed, veip=olt.bind_needs_reboot, rebooting=olt.rebooting,
            reboot_question=asked, reboot_answers=answers, delays=(olt.discovery_delay, olt.sync_delay),
            pending=(olt._hidden, olt._syncing, getattr(olt, "_new", "")))))

    input("test@192.0.2.1's password: ")
    print("\nZXAN#", end="", flush=True)
    for line in sys.stdin:
        command = line.rstrip("\r\n")
        print(command)
        if command == "exit" and olt._mode == "ZXAN#":
            if not changed:
                return
            question = UNSAVED if logout == "unsaved" else logout
            for piece in (question[:11], question[11:40], question[40:]):  # chega em pedaços
                print(piece, end="", flush=True)
                time.sleep(0.05)
            closings.append(sys.stdin.readline().rstrip("\r\n"))
            store()
            return
        if command.startswith("show "):
            try:
                print(olt.read(command))
            except KeyError:
                print("%Code 1: No related information to show.")
            store()
            print(olt._mode, end="", flush=True)
            continue
        received.append(command)
        if command == "reboot":
            print(asked, end="", flush=True)
            answers.append(sys.stdin.readline().rstrip("\r\n"))
            print(answers[-1])
        changed = changed or command != "configure terminal"
        fault = faults.get(len(received))
        olt.faults = {len(olt.sent) + 1: fault} if fault else {}
        try:
            output, prompt = olt.send(command)
        except ConnectionError:
            store()
            sys.exit(1)
        except TimeoutError:
            store()
            time.sleep(60)
            sys.exit(1)
        store()
        print(output)
        print(prompt, end="", flush=True)


if __name__ == "__main__":
    main()
