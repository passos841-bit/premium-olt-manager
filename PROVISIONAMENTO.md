# Procedimento em laboratório

Os blocos históricos abaixo são referências para o simulador. Nunca os envie ao cliente SSH.

## 15. TEMPLATE DE PROVISIONAMENTO A — VEIP SIMPLES

Padrão encontrado em equipamentos:

- HGU-MITRA/ASKY.
- HGU-MITRA.
- ONU-ASKEY.
- HG8120C.
- HUAWEI-HG8245A.

Exemplo parametrizado:

    configure terminal
    interface gpon-olt_1/8/PON
    onu ID type MODELO sn SERIAL
    exit
    interface gpon-onu_1/8/PON:ID
    name NOME
    description none
    tcont 1 profile SMARTOLT-1G-UP
    gemport 1 tcont 1
    gemport 1 traffic-limit downstream SMARTOLT-1G-DOWN
    service-port 1 vport 1 user-vlan VLAN vlan VLAN
    exit
    pon-onu-mng gpon-onu_1/8/PON:ID
    service internet gemport 1 vlan VLAN
    switchport-bind switch_0/1 veip 1
    exit
    end

Este padrão já foi executado manualmente com sucesso para duas novas HGUs da OLT AMARO.

Criar template com parâmetros validados para:

- Rack.
- Shelf.
- Slot.
- PON.
- ONU ID.
- Serial.
- Modelo.
- Nome.
- Descrição.
- VLAN.
- Perfil de upload.
- Perfil de download.

O comando write deverá permanecer bloqueado durante o desenvolvimento inicial.

## 16. TEMPLATE B — FLOW/IPHOST

Padrão observado em equipamentos ZTE-F660, HGU-MITRA e HGU-MITRA/ASKY.

Após a configuração da interface GPON:

    pon-onu-mng gpon-onu_1/8/PON:ID
    flow mode 1 tag-filter vlan-filter untag-filter discard
    flow 1 pri 0 vlan VLAN
    gemport 1 flow 1
    switchport-bind switch_0/1 iphost 1
    switchport-bind switch_0/1 veip 1
    vlan-filter-mode iphost 1 tag-filter vlan-filter untag-filter discard
    vlan-filter iphost 1 pri 0 vlan VLAN
    dhcp-ip ethuni eth_0/1 from-onu
    dhcp-ip ethuni eth_0/2 from-onu
    dhcp-ip ethuni eth_0/3 from-onu
    dhcp-ip ethuni eth_0/4 from-onu
    exit

Em alguns clientes também foram observados:

    security-mgmt 998 state enable mode forward ingress-type lan protocol web https
    security-mgmt 999 state enable ingress-type lan protocol ftp telnet ssh snmp tr069

Esses dois comandos devem ser tratados como opções históricas, não como configurações obrigatórias. Não habilitar protocolos de gerenciamento desnecessários.

Existe variação ONT-1GE com apenas eth_0/1.

Criar templates separados e versionados.

Um mesmo modelo pode utilizar diferentes padrões de provisionamento.

Não escolher automaticamente apenas pelo fabricante ou prefixo do serial.

## 24. AUTORIZAÇÃO DE NOVAS ONUs

Criar uma interface semelhante ao fluxo de autorização do SmartOLT.

Etapas:

1. Detectar ONU não autorizada.
2. Identificar serial e porta GPON.
3. Consultar modelos existentes.
4. Sugerir template compatível.
5. Permitir seleção manual.
6. Informar nome do cliente.
7. Selecionar VLAN.
8. Selecionar velocidade de upload.
9. Selecionar velocidade de download.
10. Identificar ONU ID disponível.
11. Validar que o serial não está cadastrado.
12. Validar que o ID continua disponível.
13. Gerar prévia dos comandos.
14. Simular provisionamento.
15. Solicitar aprovação explícita.
16. Executar sequencialmente quando o modo de escrita estiver autorizado.
17. Verificar a configuração final.
18. Consultar estado operacional.
19. Consultar potência óptica.
20. Registrar resultado na auditoria.

Implementar bloqueio de concorrência para impedir que operadores utilizem o mesmo ID.

Não excluir ONU automaticamente após falha parcial.

O provisionamento real permanecerá desabilitado durante o desenvolvimento inicial.

## Implementação desta versão

O formulário exige escolha e conferência de modelo, template, VLANs e perfis. Sugestões usam combinações observadas para o tipo selecionado, com prioridade da PON. Os identificadores veip-v1, flow-v1 e flow-1ge-v1 correspondem aos três geradores de premium/zte/plans.py. A simulação aceita apenas nomes normalizados. Usa user-vlan no trecho OMCI e VLAN de rede no lado da rede do service-port. Mapeamentos com valores diferentes precisam de validação de campo antes de qualquer implementação futura de escrita.

A API reconstrói registro, serviço e padrão OMCI a partir da prévia e compara com o plano. A reserva é exclusivamente local, com validade de cinco minutos. Outros sistemas, inclusive SmartOLT, não conhecem essa reserva. Não há pré-autorização para execução ou garantia de que o identificador permaneça livre na OLT. A etapa de aprovação de uma operação real não está habilitada. O simulador nunca informa que o cliente ficou online.
