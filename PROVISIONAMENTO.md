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

## Implementação desta versão (Fase 17)

### Fluxo
1. **Descoberta.** O ciclo de estado (900 s) já lê `show gpon onu uncfg`. "Buscar agora" envia só esse comando, no máximo uma vez por minuto. A tela mostra serial, OLT, slot, porta, primeira e última vez vista e se o serial já está cadastrado.
2. **Parâmetros.** Modelo, template, VLAN e perfis começam vazios. Os modelos vêm ordenados pelo uso real na porta e na OLT, com as combinações em uso e o botão "Usar". O prefixo do serial não é usado. O menor ID livre vem selecionado.
3. **Prévia.** Validação no servidor, reserva local de serial e ID por 5 minutos, comandos completos nas duas etapas e avisos de combinações nunca observadas.
4. **Confirmação administrativa.** Só admin. Digitar o serial, repetir a senha do painel, aceitar os avisos. Antes de confirmar, o servidor lê a OLT: a pendência continua, o serial não existe em nenhuma porta e o ID está livre.
5. **Execução.** Somente no simulador. Em produção o fluxo termina em "Confirmada, não executada".
6. **Verificação.** Quatro conclusões separadas: autorizada (cadastro, serviço e OMCI iguais ao plano), GPON em operação, potência lida e internet. Internet nunca é afirmada pelo painel; o administrador pode registrar, com texto, como conferiu.

### Estados
preview, approved, executing, authorized, failed (nada alterado), partial (resposta inesperada ou divergência após o cadastro), uncertain (desconexão ou timeout), rejected, cancelled, expired, resolved. `partial` e `uncertain` mantêm serial e ID bloqueados até um administrador reconciliar por leitura e descrever o que conferiu. Nada é repetido nem desfeito automaticamente. Execução interrompida por reinício do serviço vira `uncertain`.

### Executor (premium/zte/writer.py)
- Aceita somente o canal do simulador, conferido por tipo. O terminal SSH real não tem método de envio de configuração e sua lista de leituras recusa todos os comandos de escrita.
- Os comandos são regerados do plano confirmado e comparados por SHA-256. Uma segunda barreira recusa outra porta, outro ID, outro serial, outra interface, `no`, `write`, `reboot`, separadores e caracteres de controle.
- Depois do cadastro, só entra em `interface gpon-onu` se a leitura mostrar o serial e o modelo aprovados naquele ID e a interface vazia. Isso protege clientes existentes se o ID for ocupado por outro sistema (SmartOLT).
- Qualquer resposta ou prompt fora do esperado interrompe tudo. Nenhum comando é enviado depois.

## Proposta de liberação controlada (não implementada, não aprovada)

Objetivo único: cadastrar **uma** ONU nova, identificada e aprovada antes. Nada de alterar ou remover clientes, VLANs, perfis, portas ou uplinks.

1. Novo canal de escrita em módulo próprio, revisado à parte, sem mudar o executor de leitura. READ_ONLY=true continua valendo para todo o resto.
2. Liberação de uso único criada pelo administrador **no servidor** (não pelo painel): OLT, serial, porta, ID, hash dos comandos e validade de minutos. O canal real só abre se a liberação corresponder à operação confirmada, e a apaga ao começar.
3. Canal preso à chave de host da OLT cadastrada. Mesmas barreiras, conferências e interrupções do simulador.
4. Sem `write`. Sem rollback automático. Liberação nova para cada tentativa.

## Condições para autorizar a primeira ONU real

1. Autorização escrita e específica do administrador: OLT, serial, porta, ID, modelo, template, VLAN, user VLAN, perfis, nome e janela.
2. O canal real da proposta implementado, testado e aprovado. Hoje ele não existe.
3. Respostas reais da C300 capturadas em sessão acompanhada: prompts `(config)#`, `(config-if)#` e `(gpon-onu-mng)#`, retorno do comando `onu`, formato de erro. No simulador são suposições.
4. "Buscar agora" e a conferência da confirmação exercitadas na OLT real com uma ONU pendente. Na Fase 18 (16/12/2026) a busca e a recusa da confirmação foram validadas com lista vazia; o formato preenchido de `uncfg` e a leitura das 16 portas na confirmação ainda não foram validados em campo.
5. ONU de teste própria (não de cliente), em modelo, template, VLAN e perfis já em uso na mesma porta, com user VLAN igual à VLAN e nenhum aviso na prévia.
6. Ninguém autorizando ONUs no SmartOLT ou no terminal durante a janela, e decisão sobre como o SmartOLT tratará a ONU criada por fora.
7. Cópia da configuração da OLT feita pelo administrador antes, e acesso de terminal disponível durante a operação.
8. Plano manual de desfazer, executado só pelo administrador e só depois de conferir serial e ID.
9. Decisão sobre `write`: sem ele, a ONU some se a OLT reiniciar.
10. Limite de tamanho de nome e descrição aceito pela C300 confirmado.
11. Backup do painel verificado e restore-drill recente.
12. Alguém para conferir PPPoE ou DHCP e navegação do cliente depois. Recomendável uma segunda pessoa revisar a prévia (hoje o sistema permite que o mesmo admin prepare e confirme).

## Reprovisionamento individual (Fase 20, somente simulador)

Tela Provisionamento, seção "Reprovisionamento individual", só para administradores.

1. **Backup.** Informar serial, porta e ID. O servidor confere o inventário e lê a OLT: cadastro, interface, OMCI, unicidade do serial nas 16 portas e referências no running-config. Só há backup se as linhas forem exatamente as de um template (veip-v1, flow-v1, flow-1ge-v1). Seriais de referência são recusados.
2. **Prévia.** Desautorização e plano de restauração completos.
3. **Confirmação.** Serial, ID, senha e ciência de que o cliente fica sem conexão. O backup é relido e comparado.
4. **Liberação.** `docker compose exec panel python -m premium release <op_id>` no servidor, digitando o serial. Uso único, um equipamento, 10 minutos. Não existe rota web para isso.
5. **Execução (simulador).** `no onu`, conferência, cadastro, conferência, serviço, conferência. A cada conferência as outras ONUs da porta têm de estar iguais.
6. **Falha.** Para no primeiro problema. Depois do `no onu` a operação fica "Restauração pendente" ou "Resultado incerto" e bloqueia o equipamento. A retomada pede leitura, nova confirmação e nova liberação, e envia só o que falta, nunca outro `no onu`. Se o ID tiver outro equipamento ou outra configuração, nada é enviado.

Estados: preview, approved, executing, completed, failed, partial, uncertain, recovery, rejected, cancelled, expired, resolved. Só um reprovisionamento em aberto por OLT.

**A liberação não habilita escrita.** O executor aceita apenas o simulador; na OLT real o fluxo termina em "Execução bloqueada por READ_ONLY=true".

### Antes de um teste real na copa.1 (MSTC0000A001, 1/8/16:7)
- Canal de escrita real desenvolvido e revisado à parte (não existe).
- Respostas reais da C300 em modo de configuração, ao cadastrar, ao remover e ao ler uma ONU sem serviço. No simulador são suposições; a ONU recém-cadastrada pode trazer linhas padrão, o que faria a conferência parar antes do serviço.
- Tempo que a ONU leva para aceitar o cadastro depois do `no onu`.
- Itens da Fase 19: janela, pessoa no local, PPPoE e Wi-Fi anotados, SmartOLT, backup da configuração da OLT, decisão sobre `write`.
- Enquanto isso, o teste só pode ser manual, pelo roteiro em backups/fase19/.

## Canal de escrita controlada (Fase 21)

Módulo `premium/zte/channel.py`. O executor de leitura (`driver.py`) não mudou.

**Fechado em produção.** Desde a Fase 23 o painel aceita `READ_ONLY=false` somente com o alvo fixo no código e um prazo (ver `ROTEIRO-TESTE-COPA1.md`). A implantação continua em `READ_ONLY=true` e a habilitação nunca foi ativada.

**Para abrir (quando autorizado):** confirmação administrativa; liberação criada no servidor (`python -m premium release <op_id>`), uma por vez, presa a operação, OLT, serial, porta, ID e hash, 10 minutos, um uso; backup gravado antes do primeiro envio (configuração da ONU no reprovisionamento, ocupação da porta na autorização). O canal só aceita os comandos da prévia, um único `no onu` e um único cadastro. Falha de envio encerra o canal: nada é reenviado nem reconectado no meio de um bloco. O comando `release` imprime o roteiro manual.

**Padrões de uma ONU recém-cadastrada.** Depois do cadastro feito pela própria operação, linhas sem serviço são toleradas e registradas na auditoria pelo primeiro termo. Linha com serviço (tcont, gemport, service-port, switchport, flow, vlan etc.) interrompe. Antes de desautorizar a comparação é exata. Os padrões reais da C300 não foram observados.

**Depois da execução.** Releitura da configuração, demais ONUs da porta, estado GPON (espera até 2 minutos quando a ONU operava antes) e Rx. Internet continua sem verificação.

**Testado somente em simulação:** memória e uma CLI de mentira em terminal local (`tests/test_channel.py`).

### Ainda desconhecido na C300 real
Prompts e mensagens do modo de configuração além de `configure terminal` (observado em 16/12); resposta do `no onu`; padrões de uma ONU nova; leitura OMCI de ONU sem serviço; tempo para a ONU voltar; confirmação interativa em algum comando (o canal pararia por falta de prompt); comportamento do SmartOLT; `write` (não é enviado).
