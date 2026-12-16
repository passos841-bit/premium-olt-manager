# Roteiro do primeiro teste real • copa.1

**Situação:** primeira tentativa em 16/12/2026 recusada no comando 1, sem alteração. Segunda tentativa preparada (prompts reais conferidos às 18:41 UTC) e NÃO autorizada.

**Informado pelo administrador em 16/12/2026:** a copa.1 foi reservada para os testes reais; a conexão dela pode ser interrompida. Isso escolhe o alvo, mas não autoriza executar.

## Alvo
| Campo | Valor (lido em 16/12/2026 14:09 UTC) |
|---|---|
| Nome / serial | copa.1 / MSTC0000A001 |
| Porta / ID | 1/8/16 / 7 |
| Modelo / VLAN / template | HGU-MITRA/ASKY / 10 (user-vlan 10) / veip-v1 |
| Perfis | SMARTOLT-1G-UP, SMARTOLT-1G-DOWN |
| Estado / Rx | working / entre -17,50 e -17,57 dBm |
| Vizinhas na porta | ID 2 (já em DyingGasp), 4, 5, 6 |

O teste desautoriza, redescobre e reautoriza a mesma ONU. As outras 278 têm de terminar exatamente como começaram.

## Condições para iniciar (todas)
1. Revisão deste roteiro concluída e aprovação escrita da execução, com data e hora.
2. ONU ligada e com fibra, e alguém que possa olhar ou religar o equipamento.
3. Acesso de terminal à OLT testado por quem fará o plano manual, independente do painel.
4. Cópia da configuração da OLT feita no dia e guardada fora dela.
5. Roteiro manual (`backups/fase19/onu-MSTC0000A001.txt`) copiado para fora do servidor; comandos de restauração iguais aos do backup atual.
6. **SmartOLT:** anotar o registro da ONU. Ninguém operando no SmartOLT ou no terminal na janela; nela não usar "resync", "apagar" ou "autorizar". Atenção: com a ONU desautorizada o SmartOLT pode listá-la como pendente; não autorizar por lá.
7. **ReceitaNet:** confirmar se há cadastro ou automação ligada à copa.1; suspender se houver.
8. Ninguém executa `write` na OLT enquanto a ONU estiver removida (o painel não envia).
9. Sem alarmes na porta 1/8/16 e nenhuma ONU pendente em `show gpon onu uncfg`.
10. Comandos de ativação e desativação (abaixo) à mão.

## Segunda tentativa: o que já foi observado na C300 e o que falta

| Comando | Resposta | Situação |
|---|---|---|
| `configure terminal` | `%Info 20272: … CTRL/Z.`, `ZXAN(config)#` | Observado |
| `interface gpon-olt_1/8/16` / `gpon-onu_1/8/16:7` | sem texto, `ZXAN(config-if)#` | Observado |
| `pon-onu-mng gpon-onu_1/8/16:7` | sem texto, `ZXAN(gpon-onu-mng 1/8/16:7)#` | Observado |
| `exit`, `end` | sem texto, `ZXAN(config)#`, `ZXAN#` | Observado |
| `no onu 7` e `onu 7 type … sn …` | suposto: vazio ou `[Successful]` | **Não observado** |
| `name`, `description`, `tcont`, `gemport`, `service-port` | suposto: vazio ou `[Successful]` | **Não observado** |
| `service`, `switchport-bind` | suposto: vazio ou `[Successful]` | **Não observado** |
| `show gpon onu uncfg` com ONU pendente | formato tabular | **Não observado** |

Qualquer diferença para o painel. Depois do `no onu`, isso deixa a copa.1 desautorizada, e a retomada pode parar no comando seguinte com outra mensagem. **Tenha o acesso manual aberto antes de clicar.**

**Opção que elimina o desconhecido (decisão do administrador):** executar à mão, no terminal, o roteiro `backups/fase19/onu-MSTC0000A001.txt` (desautorizar, `show gpon onu uncfg`, restaurar) e copiar a transcrição. Interrompe a copa.1, é uma escrita real feita fora do painel e exige os mesmos cuidados (SmartOLT, sem `write`). Com a transcrição, o painel pode ser ajustado antes da sua execução.

## Ativar e desativar a escrita
Preparado na Fase 23 e **nunca ativado em produção**. Somente o `panel` recebe a escrita; o alvo está fixo no código. Nada é gravado em arquivo: basta subir sem as variáveis para voltar a somente leitura.

Antes, conferir que não há leitura em andamento (`docker top premium-olt-manager-panel-1 | grep -c /usr/bin/ssh` deve dar 0).

**ATIVAR** (somente com a execução aprovada; janela de 2 horas, máximo aceito 4)
```bash
cd /root/premium-olt-manager
READ_ONLY=false \
PREMIUM_WRITE_TARGET=amaro,MSTC0000A001,1/8/16,7 \
PREMIUM_WRITE_UNTIL=$(date -u -d '+2 hours' +%Y-%m-%dT%H:%M:%SZ) \
docker compose up -d --no-deps panel
docker compose exec panel python -m premium write-status
```
Esperado: `HABILITADA até …` e `ONUs no inventário: 279 | autorizada presente: 1 | aceitariam escrita agora: 1 | bloqueadas: 278`. **Qualquer outro número: desativar.**

**DESATIVAR** (sempre ao terminar, com sucesso ou não)
```bash
cd /root/premium-olt-manager
env -u READ_ONLY -u PREMIUM_WRITE_TARGET -u PREMIUM_WRITE_UNTIL docker compose up -d --no-deps --force-recreate panel
docker compose exec panel python -m premium write-status
curl -ks https://127.0.0.1:8443/health
```
Esperado: `desabilitada`, `aceitariam escrita agora: 0` e `"read_only":true`.

- Não colocar essas variáveis em `.env` nem exportar no shell.
- Vencido o prazo, o canal para de aceitar envios, inclusive no meio de uma operação (que fica `partial`/`uncertain`). Para recuperar, ativar de novo. Não iniciar a execução com menos de 30 minutos restantes.
- Ao voltar a somente leitura, liberações pendentes são apagadas. A janela aberta fica na auditoria (`write.enabled`).

## Execução pelo painel
Menu **Manutenção**. Um único passo fora do painel: a liberação, no servidor, de propósito.

**Preparar**
1. `docker compose ps` (três serviços healthy) e `docker compose exec backup python -m premium backup`.
2. **Ativar a escrita** (acima). Depois, "Gerar backup e prévia" de 1/8/16, ID 7. Conferir: serial MSTC0000A001, 9 linhas, VLAN 10 e os comandos abaixo.
3. Confirmar: serial, ID, senha e a interrupção.
4. No servidor: `docker compose exec panel python -m premium release <op_id>`, digitar `MSTC0000A001`, guardar o roteiro impresso. 10 minutos, um uso. "Atualizar" no painel.
5. Clicar em **Desautorizar e reautorizar**. Não desligar a ONU nem recriar containers.

**O que acontece, visível na auditoria da própria tela**

| Etapa | O que o painel faz | Critério para seguir | Se não cumprir |
|---|---|---|---|
| Antes | Grava a impressão digital de toda a configuração; relê a ONU | Igual ao backup | `failed`, nada enviado |
| 1. Desautorização | `no onu 7` na porta 1/8/16 | ID 7 livre, demais da porta iguais | `failed` se não aplicou; senão `partial`/`uncertain` |
| 2. Descoberta | Consulta `show gpon onu uncfg` por até 2 minutos | MSTC0000A001 pendente na porta 1/8/16 | Para com a ONU removida (`partial`) |
| 3. Reautorização | Cadastro no ID 7 e serviço | Configuração igual ao backup | `partial`/`uncertain` |
| Depois | Estado GPON e Rx; compara as demais ONUs | working; "Demais ONUs: 278 cadastros sem alteração" | Operação fica aberta (`uncertain`) |

Cadastrar, além disso, registra padrões da C300 se aparecerem (linhas sem serviço).

**Encerrar**
6. No local: PPPoE/DHCP e navegação. No SmartOLT e ReceitaNet: registro inalterado.
7. **Desativar a escrita** (acima) e registrar as evidências.

**Se a descoberta falhar:** conferir energia e fibra, "Conferir por leitura", confirmar de novo, nova liberação, executar. A retomada recadastra **sem** exigir a descoberta, para devolver o serviço. O formato real de uma linha pendente na C300 ainda não foi capturado; se for diferente do esperado, é neste ponto que o teste para. Nesse caso, copiar a saída de `show gpon onu uncfg` no terminal antes de retomar.

Conferência independente, opcional: `premium fingerprint /tmp/antes.json` antes e `--compare 1/8/16 7` depois, sem recriar o container entre os dois.

### Comandos que serão enviados, nesta ordem
```
configure terminal
interface gpon-olt_1/8/16
no onu 7
exit
end
configure terminal
interface gpon-olt_1/8/16
onu 7 type HGU-MITRA/ASKY sn MSTC0000A001
exit
end
configure terminal
interface gpon-onu_1/8/16:7
name copa.1
description none
tcont 1 profile SMARTOLT-1G-UP
gemport 1 tcont 1
gemport 1 traffic-limit downstream SMARTOLT-1G-DOWN
service-port 1 vport 1 user-vlan 10 vlan 10
exit
pon-onu-mng gpon-onu_1/8/16:7
service internet gemport 1 vlan 10
switchport-bind switch_0/1 veip 1
exit
end
```

## O que limita o efeito a esta ONU
- Lista fechada acima; um único `no onu 7` e um único cadastro, com este serial.
- O alvo está fixo no código: outro equipamento não recebe liberação, não executa, não abre o canal, e o painel nem inicia se o ambiente nomear outro.
- O canal só entra na porta e na ONU do alvo; na porta, só retira ou cadastra essa ONU.
- Antes do primeiro envio a configuração é relida e tem de ser idêntica ao backup; serial em outro lugar interrompe.
- As demais ONUs da porta 1/8/16 são relidas entre as fases.
- A própria execução compara, antes e depois, as outras 278 ONUs, os cadastros e o restante dos blocos de todas as portas e a configuração global; qualquer diferença mantém a operação aberta.

**Limites:** não se mede o tráfego das outras ONUs, só a configuração; nunca executado numa C300 real, então isto é garantia do que o painel envia, não do comportamento do equipamento. A impressão digital só vê o que aparece em `show running-config`, e mudanças feitas por outro sistema na janela também aparecem como "fora do alvo".

## Emergência
Regra geral: **não reiniciar a OLT, não usar `write`, não repetir `no onu`, não mexer em outra ONU, VLAN, perfil, porta, MikroTik ou VPN.**

| Situação | O que fazer |
|---|---|
| Resultado `failed` | A ONU não foi alterada. Encerrar o teste e desativar a escrita. |
| `partial` ou `uncertain` | "Conferir por leitura"; confirmar de novo (serial, ID, senha); nova liberação; executar. Envia só o que falta, sem desautorizar. |
| Falhou duas vezes | Parar pelo painel e fazer manualmente (abaixo). |
| Painel ou servidor indisponível | Manual, com a cópia do roteiro. |
| ID 7 com outro serial | PARAR. Não enviar nada ao ID 7. Identificar quem ocupou (SmartOLT/terminal). |
| Resposta ou pergunta inesperada da OLT | O painel para sozinho. Anotar o texto do evento "resposta inesperada" e seguir manualmente. |
| Configuração certa, sem internet | Não desautorizar de novo. Conferir óptica, roteador/PPPoE, ReceitaNet e MikroTik (somente consulta). |
| "Fora do alvo" diferente de nenhuma | Não enviar mais nada. Anotar os itens, comparar com a cópia da configuração da OLT e verificar quem mais operou. |
| Liberação expirou | Criar outra; se a prévia expirou, gerar e confirmar de novo. |

### Restauração manual
1. `show gpon onu baseinfo gpon-olt_1/8/16`: o ID 7 está livre ou é MSTC0000A001?
2. `show running-config interface gpon-onu_1/8/16:7` e `show onu running config gpon-onu_1/8/16:7`.
3. Enviar, da lista acima, somente o que falta: cadastro (se o ID 7 está livre) e depois as linhas de serviço ausentes, conferindo o prompt a cada linha.
4. `show gpon onu state gpon-olt_1/8/16`, `show pon power attenuation gpon-onu_1/8/16:7`, teste no local.
5. No painel, "Conferir por leitura" e registrar a resolução.
