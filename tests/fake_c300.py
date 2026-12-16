"""CLI de mentira da C300 num terminal local, para o canal de escrita. Nenhum soquete é aberto.

O estado fica num arquivo, então uma nova sessão encontra o que a anterior deixou.
"""
import json
import sys
import time
from pathlib import Path

from premium.zte.simulator import SimulatedChannel


def main():
    path = Path(sys.argv[1])
    saved = json.loads(path.read_text())
    olt = SimulatedChannel()
    olt.responses, olt.defaults = saved["responses"], saved["defaults"]
    # Falhas pelo número do comando de configuração, contado entre sessões.
    faults = {int(k): v for k, v in saved["faults"].items()}
    received = saved["received"]

    def store():
        path.write_text(json.dumps(dict(responses=olt.responses, defaults=olt.defaults,
                                        faults=faults, received=received)))

    input("test@192.0.2.1's password: ")
    print("\nZXAN#", end="", flush=True)
    for line in sys.stdin:
        command = line.rstrip("\r\n")
        print(command)
        if command.startswith("show "):
            try:
                print(olt.read(command))
            except KeyError:
                print("%Code 1: No related information to show.")
            print(olt._mode, end="", flush=True)
            continue
        received.append(command)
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
