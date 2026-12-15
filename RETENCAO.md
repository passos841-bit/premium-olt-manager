# Histórico de potência óptica Rx

A potência Rx das consultas em lote (e das leituras individuais) é guardada em camadas, para o banco estabilizar em vez de crescer sem limite. Nada aqui consulta a OLT: consolidação e limpeza são só no banco.

## Camadas e retenção

| Tabela | Conteúdo | Retenção |
|---|---|---|
| rx_samples | cada leitura (`batch` ou `detail`) | 7 dias |
| rx_hourly | n, média, mínimo e máximo por hora | 90 dias |
| rx_daily | n, média ponderada, mínimo e máximo por dia | 365 dias |
| rx_events | LOS, DyingGasp, offline, recuperação, crítico, saída do crítico, variação relevante | 365 dias |
| history e alarms resolvidos | histórico que já existia | 365 dias |

Todos os instantes e as chaves de hora e dia são UTC. A chave primária (OLT, serial, instante) impede duplicar a leitura de um mesmo ciclo. O bruto só é apagado depois de consolidado.

`variação relevante`: diferença em relação à leitura anterior maior ou igual a `delta_limit` da OLT. `crítico`: Rx menor ou igual a `rx_limit`.

## Manutenção

O agendador do painel executa a manutenção uma vez por hora (e logo após iniciar): importação única do histórico anterior, consolidação, limpeza e registro do tamanho em `storage_log`. Comandos manuais:

```sh
docker compose exec -T panel python -m premium maintain
docker compose exec -T panel python -m premium storage
```

`storage` mostra linhas e bytes por tabela, crescimento observado por dia e por mês (a partir do segundo dia de registros) e a estimativa em regime.

## Consulta

Painel: detalhes da ONU e cartão óptico do dashboard. API: `GET /api/rx?olt_id=&serial=&period=`. MCP: `get_onu_rx_history`.

| Período | Resolução |
|---|---|
| 24h, 7d | leituras individuais |
| 30d | médias por hora |
| 90d | médias por 6 horas |
| 1y | médias por dia |

## Falta de leitura não é perda de sinal

Sem consulta não há ponto, e o gráfico corta a linha ("sem leitura"). Perda real de sinal vem dos estados informados pela OLT: faixa vermelha para LOS e cinza para DyingGasp ou offline. Uma ONU sem leitura e sem evento não é tratada como sem sinal. O instante de um evento é o da coleta que o detectou, não o da queda física (precisão do ciclo de estado).

## Tamanho medido

Simulação em PostgreSQL 17 isolado, 235 ONUs, 48 leituras por dia, 372 dias com manutenção diária e VACUUM:

| Tabela | Linhas em regime | Tamanho com índices |
|---|---|---|
| rx_samples | 79 mil | 33 MB |
| rx_hourly | 513 mil | 93 MB |
| rx_daily | 86 mil | 14 MB |
| rx_events (6 por dia) | 2 mil | 1 MB |

Total do banco simulado: 150 MB. Rx no dia 30: ≈62 MB. No dia 90: ≈123 MB. No dia 372: ≈141 MB. Depois de 90 dias quase só a camada diária cresce, até completar 365. Manutenção em regime: ≈0,9 s. Consultas por ONU: 40 a 100 ms. Dump comprimido: 11 MB (o backup guarda 7 conjuntos).

Para 279 ONUs, a projeção proporcional é de ≈170 MB. O comando `storage` calcula com os bytes por linha das tabelas atuais, ainda pequenas, e por isso estima mais alto (≈270 MB em 15/12/2026). Número de eventos e intervalo óptico mudam o resultado.
