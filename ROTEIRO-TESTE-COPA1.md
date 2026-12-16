# Roteiro do primeiro teste real • copa.1

**Situação: preparado, NÃO autorizado.** Nada deste roteiro foi executado.

## Alvo
| Campo | Valor (lido em 16/12/2026 14:09 UTC) |
|---|---|
| Nome / serial | copa.1 / MSTC0000A001 |
| Porta / ID | 1/8/16 / 7 |
| Modelo / VLAN / template | HGU-MITRA/ASKY / 10 (user-vlan 10) / veip-v1 |
| Perfis | SMARTOLT-1G-UP, SMARTOLT-1G-DOWN |
| Estado / Rx | working / entre -17,50 e -17,57 dBm |
| Vizinhas na porta | ID 2 (já em DyingGasp), 4, 5, 6 |

O teste desautoriza e reautoriza a mesma ONU: tudo que depende dela fica sem serviço durante a janela e, se a restauração falhar, até a correção manual.

## Condições para iniciar (todas)
1. Autorização escrita do administrador para esta ONU, data e hora.
2. Saber quem usa a copa.1, com o responsável avisado. Recomendação mantida: se houver uma ONU de teste própria, fazer nela primeiro.
3. Pessoa no local, com a ONU ligada e acesso ao equipamento atrás dela. PPPoE e Wi-Fi anotados.
4. Acesso de terminal à OLT testado por quem fará o plano manual, independente do painel.
5. Cópia da configuração da OLT feita no dia e guardada fora dela.
6. Roteiro manual (`backups/fase19/onu-MSTC0000A001.txt`) copiado para fora do servidor. Conferido em 16/12: os comandos de restauração são iguais aos do backup atual.
7. **SmartOLT:** conferir o registro da ONU (serial, porta, ID, perfis, VLAN) e anotar. Ninguém operando no SmartOLT ou no terminal na janela. Não usar no SmartOLT "resync", "apagar" ou "autorizar" para esta ONU durante o teste.
8. **ReceitaNet:** confirmar se há cadastro/contrato ligado à copa.1 e se alguma automação (bloqueio, liberação, provisionamento) age sobre ela durante a janela; suspender se houver.
9. Decisão sobre `write`: o painel não envia. Ninguém deve executar `write` na OLT enquanto a ONU estiver removida.
10. Fase de habilitação concluída e revisada (abaixo).
11. Sem alarmes na porta 1/8/16 e nenhuma ONU pendente em `show gpon onu uncfg`.

## Habilitação (fase própria; hoje não é possível)
- `premium/settings.py` recusa `READ_ONLY=false`: alterar para aceitar somente junto de um alvo.
- `compose.yaml` não repassa `PREMIUM_WRITE_TARGET`: incluir.
- Trocar o rótulo "Executar no simulador" quando não for laboratório.
- Publicar com `READ_ONLY=false` e `PREMIUM_WRITE_TARGET=MSTC0000A001,1/8/16,7`.
- Ao terminar, com sucesso ou não: voltar a `READ_ONLY=true`, remover o alvo, publicar e conferir. Só manter aberto enquanto houver recuperação pendente.

## Execução (cerca de 20 minutos)
Todos os comandos no servidor, em `/root/premium-olt-manager`.

1. `docker compose ps` — três serviços healthy. Backup do banco: `docker compose exec backup python -m premium backup`.
2. Impressão digital de antes (não recriar o container até comparar):
   `docker compose exec panel python -m premium fingerprint /tmp/antes.json` — conferir **279 cadastros** (ou o total atual do painel).
3. Painel, Manutenção: "Gerar backup e prévia" de 1/8/16 ID 7 (~35 s). Conferir serial, 9 linhas e que os comandos são exatamente os da lista abaixo.
4. Confirmar: digitar serial, ID, senha e aceitar a interrupção.
5. `docker compose exec panel python -m premium release <op_id>` e digitar `MSTC0000A001`. Guardar o roteiro impresso. Validade: 10 minutos, um uso.
6. Pessoa no local pronta. Clicar em executar. Não recarregar containers nem desligar a ONU.
7. Aguardar o resultado. Esperado: `completed`, estado working, Rx próximo do anterior.
8. `docker compose exec panel python -m premium fingerprint /tmp/antes.json --compare 1/8/16 7`
   Esperado: **fora do alvo: nenhuma** (código 0). No alvo: nenhuma, ou só diferenças que se expliquem por padrões da C300.
9. No local: PPPoE/DHCP, navegação, Wi-Fi. No SmartOLT e ReceitaNet: registro inalterado.
10. Voltar a `READ_ONLY=true` (ver Habilitação) e registrar evidências.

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
- O servidor recusa qualquer outro equipamento (`PREMIUM_WRITE_TARGET`), mesmo confirmado e liberado.
- Antes do primeiro envio a configuração é relida e tem de ser idêntica ao backup; serial em outro lugar interrompe.
- As demais ONUs da porta 1/8/16 são relidas entre as fases.
- A impressão digital compara as 279 ONUs, os cadastros de todas as portas e a configuração global.

**Limites:** nunca executado numa C300 real, então isto é garantia do que o painel envia, não do comportamento do equipamento. A impressão digital só vê o que aparece em `show running-config`, e mudanças feitas por outro sistema na janela também aparecem como "fora do alvo".

## Emergência
Regra geral: **não reiniciar a OLT, não usar `write`, não repetir `no onu`, não mexer em outra ONU, VLAN, perfil, porta, MikroTik ou VPN.**

| Situação | O que fazer |
|---|---|
| Resultado `failed` | Nada foi enviado. Encerrar o teste e voltar a READ_ONLY=true. |
| `partial` ou `uncertain` | "Conferir por leitura"; confirmar de novo (serial, ID, senha); nova liberação; executar. Envia só o que falta, sem desautorizar. |
| Falhou duas vezes, ou passaram 15 minutos sem serviço | Parar pelo painel e fazer manualmente (abaixo). |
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
