# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 9. MODELOS DE ONU

Tipos configurados na OLT:

- HG8120C
- ONT-1GE
- TX-6610
- ONU-VIVO
- ZTE-F600
- ZTE-F601
- ZTE-F621
- ZTE-F622
- ZTE-F625
- ZTE-F628
- ZTE-F640
- ZTE-F641
- ZTE-F660
- HGU-MITRA
- ONU-ASKEY
- HUAWEI-HG850A
- HGU-MITRA/ASKY
- HUAWEI-HG8245A

Distribuição histórica dos tipos em utilização:

| Tipo | Quantidade |
|---|---:|
| HGU-MITRA/ASKY | 231 |
| HGU-MITRA | 30 |
| ONU-ASKEY | 12 |
| HG8120C | 3 |
| HUAWEI-HG8245A | 1 |
| ONT-1GE | 1 |
| ZTE-F660 | 1 |

Prefixos de serial encontrados:

- MSTC
- INVP
- TLCM
- ASKY
- FTTH
- ZTEG

O prefixo do serial não determina sozinho o modelo físico ou template correto.

O sistema deve aprender com configurações existentes e sugerir perfis compatíveis, permitindo confirmação manual.

Importar automaticamente novos modelos encontrados em outras OLTs.

## 10. VLANs EXISTENTES

VLANs identificadas:

- 10
- 908
- 1107
- 1108
- 1109
- 1110
- 1111
- 1112

Distribuição observada:

- PON 1: VLAN 10.
- PON 2: VLAN 10 observada.
- PON 3: VLAN 10.
- PON 4: VLAN 10.
- PON 5: VLANs 908 e 1108.
- PON 6: VLANs 1109 e 1111.
- PON 7: VLAN 1107.
- PON 8: VLANs 1108 e 1110.
- PON 9: VLAN 1109.
- PON 10: VLANs 1107, 1108, 1109 e 1112.
- PON 16: VLAN 10.

Uma porta GPON pode utilizar várias VLANs.

Importar VLANs configuradas e VLANs efetivamente utilizadas, distinguindo-as.

Preservar separadamente user-vlan e VLAN de rede.

Não criar ou modificar VLANs automaticamente.

## 23. IMPORTAÇÃO AUTOMÁTICA

Implementar sincronização capaz de importar:

- OLTs.
- Placas.
- Portas.
- Modelos.
- ONUs autorizadas.
- Perfis de velocidade.
- VLANs.
- Configuração individual.
- Padrões OMCI.
- Estados operacionais.
- Informações ópticas.

A importação deve ser somente leitura.

Não cadastrar novamente equipamentos existentes.

Evitar duplicidades.

Detectar consultas incompletas.

Não excluir registros do banco quando houver falha de comunicação.

Utilizar processamento incremental e limitar a frequência de consultas para evitar sobrecarga da OLT.

Separar estados atuais, últimos estados conhecidos e estados desconhecidos.

## 26. SUPORTE A MÚLTIPLAS OLTs

Projetar o sistema para adicionar outras OLTs futuramente.

Cada OLT deverá possuir:

- Identificação própria.
- Fabricante.
- Modelo.
- Endereço de gerenciamento.
- Porta SSH.
- Credenciais protegidas.
- Driver.
- Configurações de compatibilidade.
- Timeout.
- Frequência de sincronização.
- Catálogo de modelos.
- Perfis.
- VLANs.
- Templates.

Começar pela ZTE C300 AMARO.

Preparar arquitetura extensível para outros equipamentos ZTE, Huawei e FiberHome, sem declarar suporte a equipamentos ainda não testados.

## 28. SEGURANÇA OBRIGATÓRIA

A OLT AMARO é um equipamento de produção que atende centenas de clientes.

É proibido durante o desenvolvimento:

- Reiniciar a OLT.
- Reiniciar placas.
- Reiniciar ONUs.
- Excluir ONUs.
- Alterar clientes existentes.
- Desativar portas.
- Ativar portas desativadas.
- Modificar VLANs.
- Modificar uplinks.
- Alterar perfis existentes.
- Alterar usuários da OLT.
- Alterar VPNs.
- Alterar configurações do MikroTik.
- Alterar BGP.
- Alterar PPPoE.
- Alterar o failover.
- Desativar SSH ou Telnet.
- Modificar a integração original do SmartOLT.

Implementar READ_ONLY habilitado por padrão.

Utilizar lista explícita de comandos de leitura permitidos no executor.

Bloquear comandos de configuração e alterações no backend, não somente na interface.

Não considerar a seleção Ask for approval como substituição dos controles de segurança da aplicação.

A execução real de provisionamento deverá exigir liberação posterior do administrador e aprovação específica da operação.

Testar comandos de escrita exclusivamente em simuladores e fixtures nesta fase.
