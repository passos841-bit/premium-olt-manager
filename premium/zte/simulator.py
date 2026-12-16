"""Respostas sintéticas para testes, com duas medições históricas fornecidas.

Nunca usar este módulo como fonte de sincronização de uma OLT cadastrada.
"""
from .collector import _read_inventory
from .driver import allow


class SimulatedOLT:
    def __init__(self):
        self.commands = []
        self.responses = {
            "show card": """Rack Shelf Slot CfgType RealType Port HardVer SoftVer Status
1 1 0 PRWG PRWG 0 V1.0.0 INSERVICE
1 1 1 PRWG PRWG 0 V1.0.0 NOPOWER
1 1 8 GTGH GTGHG 16 V1.0.0 V2.1.0 INSERVICE
1 1 10 SCXN SCXN 4 V1.0.0 V2.1.0 STANDBY
1 1 11 SCXN SCXN 4 V1.0.0 V2.1.0 INSERVICE
1 1 19 HUVQ HUVQ 4 V1.0.0 V2.1.0 INSERVICE
1 1 20 HUVQ HUVQ 4 V1.0.0 V2.1.0 INSERVICE""",
            "show onu-type gpon": """ONU type name: HGU-MITRA/ASKY
PON type: gpon
ONU type name: ONT-1GE
PON type: gpon""",
            "show gpon profile tcont": """Profile name :SMARTOLT-1G-UP
Type FBW(kbps) ABW(kbps) MBW(kbps)
5 64 64 1048064""",
            "show gpon profile traffic": """Profile name : SMARTOLT-1G-DOWN
SIR(kbps) PIR(kbps) CBS(bytes) PBS(bytes)
1048064 1048064 1023 1023""",
            "show gpon onu uncfg": """OnuIndex Sn State
gpon-onu_1/8/1:1 TEST00000001 unknown""",
            "show running-config": "vlan database\n vlan 10,908,1107-1112\n!\nend",
        }
        for port in range(1, 17):
            suffix = f"gpon-olt_1/8/{port}"
            admin = "shutdown\n" if port in range(11, 16) else ""
            self.responses[f"show running-config interface {suffix}"] = f"interface {suffix}\n{admin}!\n"
            self.responses[f"show gpon onu baseinfo {suffix}"] = "OnuIndex Type Mode AuthInfo State\n"
            self.responses[f"show gpon onu state {suffix}"] = "OnuIndex Admin State OMCC State O7 State Phase State\n"
        for oid, sn, rx, tx, up, send, recv, down in [
            (48, "INVP0000A002", -20.557, 2.609, 23.166, 6.664, -17.774, 24.438),
            (52, "MSTC0000A003", -24.430, 1.917, 26.347, 6.660, -18.478, 25.138),
        ]:
            index = f"gpon-onu_1/8/1:{oid}"
            self.responses["show running-config interface gpon-olt_1/8/1"] += (
                f" onu {oid} type HGU-MITRA/ASKY sn {sn}\n")
            self.responses["show gpon onu baseinfo gpon-olt_1/8/1"] += (
                f"{index} HGU-MITRA/ASKY sn SN:{sn} ready\n")
            self.responses["show gpon onu state gpon-olt_1/8/1"] += (
                f"{index} enable enable operation working\n")
            self.responses["show pon power onu-rx gpon-olt_1/8/1"] = self.responses.get(
                "show pon power onu-rx gpon-olt_1/8/1", "Onu                 Rx power   \n"
                "------------------------------------\n") + f"{index}    {rx:.3f}(dbm)\n"
            self.responses[f"show running-config interface {index}"] = f"""interface {index}
 name LAB-{oid}
 description none
 tcont 1 profile SMARTOLT-1G-UP
 gemport 1 tcont 1
 gemport 1 traffic-limit downstream SMARTOLT-1G-DOWN
 service-port 1 vport 1 user-vlan 10 vlan 10
!"""
            self.responses[f"show onu running config {index}"] = f"""pon-onu-mng {index}
 service internet gemport 1 vlan 10
 switchport-bind switch_0/1 veip 1
!"""
            self.responses[f"show pon power attenuation {index}"] = f"""OLT ONU Attenuation
 up Rx :{rx}(dbm) Tx:{tx}(dbm) {up}(dB)
 down Tx :{send}(dbm) Rx:{recv}(dbm) {down}(dB)"""
        self.responses["show gpon onu state gpon-olt_1/8/1"] += "ONU Number: 2/2"

    def read(self, command):
        allow(command)
        self.commands.append(command)
        return self.responses[command]


class SimulatedChannel(SimulatedOLT):
    """OLT de mentira que aceita configuração. Existe só em laboratório e testes.

    `faults` mapeia o número do comando enviado (a partir de 1) para "disconnect", "timeout",
    "error", "prompt" ou "silent" (confirma sem aplicar)."""

    def __init__(self, faults=None, state="working"):
        super().__init__()
        self.sent = []
        self.faults = dict(faults or {})
        self.state = state
        self._mode = "ZXAN#"
        self._target = None
        self._lost = False

    def read(self, command):
        if self._lost:
            raise ConnectionError("Sessão simulada encerrada.")
        allow(command)
        self.commands.append(command)
        if command not in self.responses and command.startswith("show running-config interface gpon-onu_"):
            index = command.rsplit(" ", 1)[1]
            return f"interface {index}\n!"
        if command not in self.responses and command.startswith("show onu running config gpon-onu_"):
            raise KeyError(command)  # ONU sem serviço: a leitura não devolve bloco OMCI
        return self.responses[command]

    def send(self, command):
        if self._lost:
            raise ConnectionError("Sessão simulada encerrada.")
        self.sent.append(command)
        fault = self.faults.get(len(self.sent))
        if fault == "disconnect":
            self._lost = True
            raise ConnectionError("Desconexão simulada.")
        if fault == "timeout":
            self._lost = True
            raise TimeoutError("Tempo simulado excedido.")
        if fault == "error":
            return "%Code 20203-SIMULADO : Invalid input detected.", self._mode
        if fault != "silent":
            self._apply(command)
        if command == "configure terminal" or command == "exit":
            self._mode = "ZXAN(config)#"
        elif command.startswith("interface "):
            self._mode = "ZXAN(config-if)#"
        elif command.startswith("pon-onu-mng "):
            self._mode = "ZXAN(gpon-onu-mng)#"
        elif command == "end":
            self._mode = "ZXAN#"
        return "", "ZXAN(config)#" if fault == "prompt" else self._mode

    def _apply(self, command):
        words = command.split()
        if command.startswith(("interface ", "pon-onu-mng ")):
            self._target = (words[0], words[1])
        elif command in ("exit", "end"):
            self._target = None
        elif words[0] == "onu" and self._target:
            self._register(self._target[1].removeprefix("gpon-olt_"), int(words[1]), words[3], words[5])
        elif self._target and self._target[0] == "interface":
            self._append(f"show running-config interface {self._target[1]}", f"interface {self._target[1]}", command)
        elif self._target:
            self._append(f"show onu running config {self._target[1]}", f"pon-onu-mng {self._target[1]}", command)

    def _append(self, key, header, line):
        body = self.responses.get(key, header + "\n!").removesuffix("!")
        self.responses[key] = f"{body} {line}\n!"

    def _register(self, pon, onu_id, model, serial):
        port = f"gpon-olt_{pon}"
        index = f"gpon-onu_{pon}:{onu_id}"
        self.responses[f"show running-config interface {port}"] += f" onu {onu_id} type {model} sn {serial}\n"
        self.responses[f"show gpon onu baseinfo {port}"] += f"{index} {model} sn SN:{serial} ready\n"
        states = self.responses[f"show gpon onu state {port}"]
        rows = [line for line in states.splitlines() if not line.startswith("ONU Number")]
        rows.append(f"{index} enable enable operation {self.state}")
        self.responses[f"show gpon onu state {port}"] = "\n".join(rows)
        self.responses[f"show pon power attenuation {index}"] = (
            "OLT ONU Attenuation\n up Rx :-21.0(dbm) Tx:2.0(dbm) 23.0(dB)\n down Tx :6.0(dbm) Rx:-19.5(dbm) 25.5(dB)")
        waiting = self.responses["show gpon onu uncfg"].splitlines()
        self.responses["show gpon onu uncfg"] = "\n".join(line for line in waiting if serial not in line)


def fixture() -> dict:
    return _read_inventory(SimulatedOLT(), {}, 0, 5)
