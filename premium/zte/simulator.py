"""Respostas sintéticas para testes, com duas medições históricas fornecidas.

Nunca usar este módulo como fonte de sincronização de uma OLT cadastrada.
"""
import re

from .collector import _read_inventory
from .driver import allow

# Texto observado na C300 ao entrar em configuração.
CONFIG_BANNER = "%Info 20272: Enter configuration commands, one per line.  End with CTRL/Z."
SUCCESS = ".[Successful]"                     # `no onu` e cadastro
NO_PENDING = "%Code 62310-GPONSRV : No related information to show."
PENDING_HEADER = "OnuIndex                 Sn                  State"
NP_ERROR = "%Code 63865-GPONRM : Execute error in NP."  # bind com a ONU ainda em syncMib
UNSAVED = "The configuration is changed,confirm to logout without saving? [yes/no]:"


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
            port = "show running-config interface gpon-olt_1/8/1"
            body = self.responses[port].rstrip().removesuffix("!").rstrip()
            self.responses[port] = f"{body}\n  onu {oid} type HGU-MITRA/ASKY sn {sn}\n!"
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
        self.defaults = dict(interface=[], omci=[])  # linhas que um cadastro novo "traz sozinho"
        self.faults = dict(faults or {})
        self.state = state
        self.discovery_delay = 0  # consultas sem pendência antes de a ONU reaparecer
        self.sync_delay = 0       # consultas de estado em syncMib depois do cadastro
        self.bind_needs_reboot = False  # HGU que só aceita o bind durante um reinício
        self.rebooting = 0              # consultas de estado até voltar a working
        self._hidden = self._syncing = 0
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
        if command == "show running-config":
            return "\n".join([self.responses[command].removesuffix("end").rstrip()] + [
                self.responses[k] for k in sorted(self.responses)
                if k.startswith(("show running-config interface ", "show onu running config "))] + ["end"])
        if command == "show gpon onu uncfg" and self._hidden:
            self._hidden -= 1
            return NO_PENDING
        answer = self.responses[command]
        if self.rebooting and command.startswith("show gpon onu state "):
            self.rebooting -= 1
            return re.sub(r"(?m)^(%s\s+\S+)\s+enable\s+operation\s+\S+" % re.escape(self._new),
                          r"\1 disable operation OffLine", answer)
        if self._syncing and command.startswith("show gpon onu state "):
            self._syncing -= 1
            return re.sub(r"(?m)^(%s\s+\S+)\s+enable\s+operation\s+\S+" % re.escape(self._new),
                          r"\1 disable syncMib", answer)
        if self._syncing and command == f"show pon power attenuation {self._new}":
            return "OLT ONU Attenuation\n up Rx :N/A Tx:N/A N/A\n down Tx :N/A Rx:N/A N/A"
        return answer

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
        if command == "reboot":
            self.rebooting = 2
        if command.startswith("switchport-bind ") and (self._syncing or (self.bind_needs_reboot and (not self.rebooting or self.bind_needs_reboot == "always"))):
            return NP_ERROR, self._mode
        if fault != "silent":
            self._apply(command)
        if command == "configure terminal" or command == "exit":
            self._mode = "ZXAN(config)#"
        elif command.startswith("interface "):
            self._mode = "ZXAN(config-if)#"
        elif command.startswith("pon-onu-mng "):
            self._mode = f'ZXAN(gpon-onu-mng {command.split("_", 1)[1]})#'
        elif command == "end":
            self._mode = "ZXAN#"
        output = (CONFIG_BANNER if command == "configure terminal"
                  else SUCCESS if re.match(r"(no )?onu \d+", command) else "")
        return output, "ZXAN(inesperado)#" if fault == "prompt" else self._mode

    def _apply(self, command):
        words = command.split()
        if command.startswith(("interface ", "pon-onu-mng ")):
            self._target = (words[0], words[1])
        elif command in ("exit", "end", "configure terminal"):
            self._target = None
        elif words[:2] == ["no", "onu"] and self._target:
            self._remove(self._target[1].removeprefix("gpon-olt_"), int(words[2]))
        elif words[0] == "onu" and self._target:
            self._register(self._target[1].removeprefix("gpon-olt_"), int(words[1]), words[3], words[5])
        elif self._target and self._target[0] == "interface":
            self._append(f"show running-config interface {self._target[1]}", f"interface {self._target[1]}", command)
        elif self._target and command != "reboot":  # reiniciar é uma ação, não vira configuração
            self._append(f"show onu running config {self._target[1]}", f"pon-onu-mng {self._target[1]}", command)

    def _remove(self, pon, onu_id):
        port, index = f"gpon-olt_{pon}", f"gpon-onu_{pon}:{onu_id}"
        config = f"show running-config interface {port}"
        found = re.search(rf"(?m)^[ \t]*onu {onu_id} type \S+ sn (\S+)[ \t]*\n", self.responses[config])
        if not found:
            return
        self.responses[config] = self.responses[config].replace(found[0], "")
        for key in (f"show gpon onu baseinfo {port}", f"show gpon onu state {port}"):
            self.responses[key] = "".join(
                line for line in self.responses[key].splitlines(True)
                if not line.startswith("ONU Number")
                and line.split()[:1] not in ([index], [f"{pon}:{onu_id}"]))
        for key in (f"show running-config interface {index}", f"show onu running config {index}",
                    f"show pon power attenuation {index}"):
            self.responses.pop(key, None)
        waiting = [x for x in self.responses["show gpon onu uncfg"].splitlines() if x.startswith("gpon-onu_")]
        used = {x.split()[0] for x in waiting}
        temporary = next(f"gpon-onu_{pon}:{n}" for n in range(1, 129) if f"gpon-onu_{pon}:{n}" not in used)
        self.responses["show gpon onu uncfg"] = "\n".join([PENDING_HEADER, *waiting, f"{temporary}        {found[1]}        unknown"])
        self._hidden = self.discovery_delay

    def install(self, pon, onu_id, serial, lines, omci, model="HGU-MITRA/ASKY"):
        """Coloca uma ONU já configurada no simulador, para ensaiar o reprovisionamento."""
        saved, self.defaults = self.defaults, dict(interface=[], omci=[])
        self._register(pon, onu_id, model, serial)
        self.defaults = saved
        index = f"gpon-onu_{pon}:{onu_id}"
        for line in lines:
            self._append(f"show running-config interface {index}", f"interface {index}", line)
        for line in omci:
            self._append(f"show onu running config {index}", f"pon-onu-mng {index}", line)

    def _append(self, key, header, line):
        body = self.responses.get(key, header + "\n!").removesuffix("!")
        word = line.split()[0]
        for head in ("name ", "description ", "tcont 1 profile ", "gemport 1 traffic-limit downstream "):
            if line.startswith(head):  # a C300 substitui, não acumula
                body = "".join(x for x in body.splitlines(True) if not x.strip().startswith(head))
        self.responses[key] = f"{body} {line}\n!"

    def _register(self, pon, onu_id, model, serial):
        port = f"gpon-olt_{pon}"
        index = f"gpon-onu_{pon}:{onu_id}"
        config = f"show running-config interface {port}"
        # As respostas reais terminam sem quebra de linha.
        body = self.responses[config].rstrip().removesuffix("!").rstrip()
        self.responses[config] = f"{body}\n  onu {onu_id} type {model} sn {serial}\n!"
        self.responses[f"show gpon onu baseinfo {port}"] += f"{index} {model} sn SN:{serial} ready\n"
        states = self.responses[f"show gpon onu state {port}"]
        rows = [line for line in states.splitlines() if not line.startswith("ONU Number")]
        rows.append(f"{index} enable enable operation {self.state}")
        self.responses[f"show gpon onu state {port}"] = "\n".join(rows)
        self.responses[f"show pon power attenuation {index}"] = (
            "OLT ONU Attenuation\n up Rx :-21.0(dbm) Tx:2.0(dbm) 23.0(dB)\n down Tx :6.0(dbm) Rx:-19.5(dbm) 25.5(dB)")
        for line in self.defaults["interface"]:
            self._append(f"show running-config interface {index}", f"interface {index}", line)
        for line in self.defaults["omci"]:
            self._append(f"show onu running config {index}", f"pon-onu-mng {index}", line)
        waiting = [x for x in self.responses["show gpon onu uncfg"].splitlines()
                   if x.startswith("gpon-onu_") and serial not in x]
        self.responses["show gpon onu uncfg"] = "\n".join([PENDING_HEADER, *waiting]) if waiting else NO_PENDING
        self._new, self._syncing = index, self.sync_delay


def fixture() -> dict:
    return _read_inventory(SimulatedOLT(), {}, 0, 5)
