# Catálogo do operador • ZTE C300

As referências abaixo delimitam o que pode ser considerado para leitura. A lista efetiva está no driver. O comando ambíguo permanece fora do executor.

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

## Escopo do driver entregue

A expressão fechada em premium/zte/driver.py valida a linha inteira antes de abrir o terminal. Nem o navegador nem o MCP recebem um executor genérico. A entrada em enable pertence somente ao diálogo de autenticação. O coletor utiliza leituras selecionadas de acordo com placa, PON, estado e cursor. O show running-config completo é processado em memória apenas para a lista de VLANs e não é preservado. A sintaxe de versão continua sem confirmação. Nenhum comando alternativo foi acrescentado.

A sessão simulada cobre os prompts e exemplos conhecidos. Para aceitar a integração, comparar as respostas reais sanitizadas das revisões locais de firmware sem despejar a configuração completa em arquivos, chamados, chats ou logs.

## Consulta óptica em lote (comprovada em 15/12/2026)

`show pon power onu-rx gpon-olt_1/8/N` devolve, em um único comando, a potência de recepção de todas as ONUs da porta. Formato real da V4.8.35: cabeçalho `Onu  Rx power`, linha separadora e uma linha por ONU, `gpon-onu_1/8/N:ID  -24.400(dbm)`. ONUs fora de operação aparecem como `N/A`. Não há linha de total. Validada na porta 1/8/6 (5 ONUs, 2,4 s) e na 1/8/1 (52 ONUs, 13,2 s).

Entrega só ONU Rx. TX da ONU, Rx da OLT e atenuações continuam vindo de `show pon power attenuation gpon-onu_X:Y`, por ONU, em rodízio. `show pon power attenuation gpon-olt_X` foi testado e a CLI o recusa (erro de sintaxe, sem efeito). O comando em lote está no executor como correspondência integral, uma porta por vez. Diferença medida entre as duas leituras, em 22 ONUs lidas em horários diferentes: no máximo 0,146 dB.

## Custo medido por comando (AMARO, sessão única, com 0,5 s de intervalo mínimo)

| Comando | Tempo |
|---|---|
| show card | ≈3,5 s |
| porta: config, baseinfo, state | ≈0,4 / 0,6 / 0,7 s |
| ONU: interface, OMCI, atenuação | ≈0,3 / 0,5 / 1,0 s (≈1,7 s por ONU no total) |
| Rx em lote por porta | ≈0,25 s por ONU |

Ciclo de estado (estrutura e estados): 43 comandos, ≈27 s. Ciclo óptico (estado, Rx em lote e 15 ONUs de detalhe): 97 comandos, ≈117 s. Importação única dos 249 detalhes restantes: 2 sessões, ≈310 s cada.

## Observado na C300 AMARO (16/12/2026)

`configure terminal` em `ZXAN#` responde `%Info 20272: Enter configuration commands, one per line. End with CTRL/Z.` e passa ao prompt `ZXAN(config)#`.

Transcrição do administrador (16/12/2026), somente entrada e saída de contextos:

```
ZXAN#configure terminal
%Info 20272: Enter configuration commands, one per line. End with CTRL/Z.
ZXAN(config)#interface gpon-olt_1/8/16
ZXAN(config-if)#exit
ZXAN(config)#interface gpon-onu_1/8/16:7
ZXAN(config-if)#exit
ZXAN(config)#pon-onu-mng gpon-onu_1/8/16:7
ZXAN(gpon-onu-mng 1/8/16:7)#exit
ZXAN(config)#end
ZXAN#
```

Teste manual (16/12/2026): `no onu 7` e `onu 7 type … sn …` respondem `.[Successful]`; linhas de serviço não respondem texto. `show gpon onu uncfg` sem pendência: `%Code 62310-GPONSRV : No related information to show.`. Ao sair de `ZXAN#` com alterações não salvas: `The configuration is changed,confirm to logout without saving? [yes/no]:`.
