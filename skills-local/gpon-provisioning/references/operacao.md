# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 5. INFRAESTRUTURA VPN JÁ CONFIGURADA

Existe uma VPN WireGuard operacional entre a VPS e a CCR AMARO.

VPS:

- Interface: wg-amaro.
- IP VPN: 10.99.0.1/30.
- Porta UDP: 51820.
- Serviço: wg-quick@wg-amaro.
- Inicialização automática habilitada.
- Arquivo: /etc/wireguard/wg-amaro.conf.
- MTU: 1420.

MikroTik:

- Nome: MikroTik-AMARO.
- RouterOS: 7.22.3.
- Interface WireGuard: WG-PREMIUM-OLT.
- IP VPN: 10.99.0.2/30.
- Porta UDP: 51821.
- Keepalive: 25 segundos.
- IP público observado: 198.51.100.25.

Roteamento:

- Destino 192.0.2.10/32 através de wg-amaro.
- NAT específico no MikroTik.
- Origem apresentada à OLT: 192.0.2.11.
- Firewall permite SSH TCP 22 e ICMP para a OLT.
- Outros acessos iniciados pela VPS através da VPN estão bloqueados.

Testes concluídos:

- Handshake WireGuard: sucesso.
- Ping VPS até MikroTik: 1,077 ms.
- Ping VPS até OLT: 1,521 ms.
- Perda de pacotes: 0%.
- SSH direto da VPS até a OLT: sucesso.

A VPN original SmartOLT-VPN continua existente e deve ser preservada.

Não modificar a VPN, firewall, NAT, roteamento, BGP, failover, PPPoE ou configurações do MikroTik.

## 6. OLT DE PRODUÇÃO

- Nome: OLT-ZTE-COND-AMARO.
- Fabricante: ZTE.
- Modelo: C300.
- Hostname CLI: ZXAN.
- Versão registrada na configuração: V4.8.35.
- IP: 192.0.2.10.
- Porta SSH: 22.
- Usuário: usuario-olt.
- Autenticação: senha.
- Modo privilegiado: enable.
- Telnet também habilitado, preservar.
- Aproximadamente 279 ONUs autorizadas.

O acesso SSH já foi validado.

Comando simplificado:

    ssh olt-amaro

Configuração existente:

    /root/.ssh/olt-amaro.conf

Parâmetros:

    Host olt-amaro
        HostName 192.0.2.10
        User zte
        Port 22
        ConnectTimeout 10
        HostKeyAlgorithms +ssh-rsa
        Ciphers +aes128-cbc
        StrictHostKeyChecking yes
        ServerAliveInterval 15
        ServerAliveCountMax 3

A configuração principal do SSH inclui esse arquivo.

A impressão digital RSA registrada é:

    SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA

Preservar a verificação da chave do servidor.

Não habilitar algoritmos legados globalmente.

Solicite as senhas de autenticação e enable através de mecanismo seguro quando necessário.

Não registrar senhas no código, Git, logs, relatórios ou prompts.

## 7. HARDWARE DA OLT

Resultado real do comando show card:

| Rack | Shelf | Slot | CfgType | RealType | Portas | Status |
|---|---|---|---|---|---|---|
| 1 | 1 | 0 | PRWG | PRWG | 0 | INSERVICE |
| 1 | 1 | 1 | PRWG | PRWG | 0 | NOPOWER |
| 1 | 1 | 8 | GTGH | GTGHG | 16 | INSERVICE |
| 1 | 1 | 10 | SCXN | SCXN | 4 | STANDBY |
| 1 | 1 | 11 | SCXN | SCXN | 4 | INSERVICE |
| 1 | 1 | 19 | HUVQ | HUVQ | 4 | INSERVICE |
| 1 | 1 | 20 | HUVQ | HUVQ | 4 | INSERVICE |

Hardware V1.0.0.

Versão de software das placas GPON, SCXN e HUVQ: V2.1.0.

## 8. INVENTÁRIO GPON CONHECIDO

| Porta GPON | ONUs cadastradas |
|---|---:|
| 1/8/1 | 52 |
| 1/8/2 | 51 |
| 1/8/3 | 58 |
| 1/8/4 | 39 |
| 1/8/5 | 27 |
| 1/8/6 | 5 |
| 1/8/7 | 7 |
| 1/8/8 | 9 |
| 1/8/9 | 13 |
| 1/8/10 | 13 |
| 1/8/11 | 0 |
| 1/8/12 | 0 |
| 1/8/13 | 0 |
| 1/8/14 | 0 |
| 1/8/15 | 0 |
| 1/8/16 | 5 |

Total histórico: 279 ONUs.

Portas 11 a 15 estão administrativamente desativadas.

Importar o inventário atualizado diretamente da OLT.

Nunca ativar portas desativadas automaticamente.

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

## 11. PERFIS DE UPLOAD T-CONT

Valores em kbps.

| Perfil | Tipo | FBW | ABW | MBW |
|---|---:|---:|---:|---:|
| default | 1 | 10000 | 0 | 0 |
| SMARTOLT-VOIPMNG-10M | 5 | 128 | 1024 | 11264 |
| SMARTOLT-IPTV-10M-UP | 5 | 512 | 1024 | 11264 |
| SMARTOLT-1G-UP | 5 | 64 | 64 | 1048064 |
| SMARTOLT-300M-UP | 5 | 64 | 64 | 314624 |
| SMARTOLT-200M-UP | 5 | 64 | 64 | 209664 |
| SMARTOLT-400M-UP | 5 | 64 | 64 | 419328 |

## 12. PERFIS DE DOWNLOAD

| Perfil | SIR | PIR | CBS | PBS |
|---|---:|---:|---|---|
| default | 9953280 | 9953280 | default | default |
| SMARTOLT-VOIPMNG-10M | 10480 | 11264 | default | default |
| SMARTOLT-IPTV-50M-DOWN | 56320 | 56320 | default | default |
| SMARTOLT-1G-DOWN | 1048064 | 1048064 | 1023 | 1023 |
| SMARTOLT-300M-DOWN | 314624 | 314624 | 1023 | 1023 |
| SMARTOLT-200M-DOWN | 209664 | 209664 | 1023 | 1023 |
| SMARTOLT-400M-DOWN | 419328 | 419328 | 1023 | 1023 |

Os perfis SMARTOLT estão armazenados na própria OLT e devem ser reutilizados.

Não dependem da assinatura SmartOLT para continuar existindo.

Não presumir que todas as ONUs utilizam o perfil de 1G. Importar o perfil real de cada cliente.

## 13. COMANDOS ZTE COMPROVADAMENTE FUNCIONAIS

Consultar placas:

    show card

Consultar modelos:

    show onu-type gpon

Consultar perfis:

    show gpon profile tcont
    show gpon profile traffic

Consultar ONUs aguardando autorização:

    show gpon onu uncfg

Quando não há ONUs pendentes, retorna:

    %Code 62310-GPONSRV : No related information to show.

Interpretar como lista vazia, não como erro.

Consultar inventário de uma porta:

    show gpon onu baseinfo gpon-olt_1/8/1

Consultar estado operacional:

    show gpon onu state gpon-olt_1/8/1

Consultar configuração da porta:

    show running-config interface gpon-olt_1/8/1

Consultar configuração individual:

    show running-config interface gpon-onu_1/8/1:48

Consultar configuração OMCI:

    show onu running config gpon-onu_1/8/1:48

Consultar potência óptica:

    show pon power attenuation gpon-onu_1/8/1:48

Consultar SSH:

    show ssh

Consultar configuração completa:

    show running-config

A configuração completa pode conter informações sensíveis. Sanitizar os dados e evitar armazenamento desnecessário.

O comando show version apresentou ambiguidade. Descobrir a sintaxe correta mediante ajuda da CLI.

Não inventar comandos ZTE. Validar sua compatibilidade antes de utilizar.

## 14. DRIVER SSH

Implementar um driver específico para ZTE C300.

Características obrigatórias:

- Sessão SSH interativa.
- Suporte a ssh-rsa e aes128-cbc exclusivamente para equipamentos legados cadastrados.
- Verificação de chave do servidor.
- Identificação dos prompts ZXAN>, ZXAN# e ZXAN(config)#.
- Autenticação inicial.
- Autenticação enable.
- Tratamento de paginação.
- Tratamento de quebra de linhas.
- Controle de timeout.
- Fila de comandos por equipamento.
- Limitação de concorrência.
- Reconexão para consultas de leitura.
- Sanitização de logs.
- Detecção de respostas incompletas.
- Identificação de erros específicos da ZTE.

A OLT pode encerrar sessões ociosas.

Nunca considerar um comando executado apenas porque foi enviado.

Aguardar a resposta e o prompt correto.

Nunca repetir automaticamente comandos de escrita após timeout ou desconexão.

Validar o estado real antes de decidir qualquer recuperação.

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

## 17. EXEMPLOS REAIS PARA TESTES

HGU A:

- Interface: 1/8/1:48.
- Serial: INVP0000A002.
- Tipo: HGU-MITRA/ASKY.
- VLAN: 10.
- Upload: SMARTOLT-1G-UP.
- Download: SMARTOLT-1G-DOWN.
- Estado observado: working.
- OLT Rx: -20.557 dBm.
- ONU Tx: 2.609 dBm.
- OLT Tx: 6.664 dBm.
- ONU Rx: -17.774 dBm.
- Atenuação upstream: 23.166 dB.
- Atenuação downstream: 24.438 dB.

HGU B:

- Interface: 1/8/1:52.
- Serial: MSTC0000A003.
- Tipo: HGU-MITRA/ASKY.
- VLAN: 10.
- Upload: SMARTOLT-1G-UP.
- Download: SMARTOLT-1G-DOWN.
- Estado observado: working.
- OLT Rx: -24.430 dBm.
- ONU Tx: 1.917 dBm.
- OLT Tx: 6.660 dBm.
- ONU Rx: -18.478 dBm.
- Atenuação upstream: 26.347 dB.
- Atenuação downstream: 25.138 dB.

Essas duas ONUs já estão autorizadas.

Nunca tentar cadastrar novamente esses seriais.

Utilizar como referências para validar os parsers e templates.

## 22. GERENCIAMENTO DE ONUs

Exibir:

- Nome do cliente.
- Número de série.
- Modelo físico quando identificado.
- Tipo configurado.
- OLT.
- Rack.
- Shelf.
- Slot.
- PON.
- ONU ID.
- VLAN.
- Perfil de upload.
- Perfil de download.
- Estado administrativo.
- Estado operacional.
- Estado OMCC.
- Estado de configuração.
- OLT Rx.
- OLT Tx.
- ONU Rx.
- ONU Tx.
- Atenuação upstream.
- Atenuação downstream.
- Histórico.
- Horário da última atualização.

Permitir filtros por OLT, porta, serial, modelo, VLAN, estado e sinal.

Interpretar corretamente:

- working: ONU operacional na rede GPON.
- LOS: perda de sinal óptico.
- DyingGasp: indicação de perda de alimentação ou desligamento.

Não confundir ONU working com conexão PPPoE ou navegação na internet confirmada.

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

## 25. MONITORAMENTO ÓPTICO

Criar:

- Consultas periódicas.
- Histórico de potência.
- Gráficos por ONU.
- Alertas configuráveis.
- Detecção de degradação.
- Registro de LOS e DyingGasp.
- Histórico de indisponibilidade.
- Resumo por porta GPON.

Os limites ópticos devem ser configuráveis conforme fabricante e classe óptica.

Não reiniciar automaticamente ONUs com problemas.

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
