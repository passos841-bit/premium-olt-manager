# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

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

## 21. DASHBOARD

Apresentar:

- Total de OLTs.
- OLTs online.
- OLTs offline.
- Total de ONUs cadastradas.
- ONUs online.
- ONUs offline.
- ONUs em LOS.
- ONUs em DyingGasp.
- ONUs pendentes.
- ONUs com sinal crítico.
- Ocupação das portas GPON.
- Distribuição por modelo.
- Distribuição por VLAN.
- Histórico de disponibilidade.
- Histórico de potência óptica.
- Alarmes recentes.
- Última sincronização.

Os valores devem ser provenientes de consultas reais.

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
