# premium-olt-mcp

Processo local sob demanda por stdio. Não escuta porta, não executa comandos SSH e não inicia a agenda. O MCP usa a mesma camada Service, uma conta exclusiva, sessão revogável e auditoria. Dados são obtidos da última coleta. A comunicação JSON-RPC usa uma mensagem por linha. A negociação inclui as revisões de 2024-11-05 a 2025-11-25 listadas em premium/mcp.py. Referência de protocolo em [MCP tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).

## Preparar

Com o banco e painel já saudáveis, crie a conta uma vez. A senha de alta entropia é gerada no volume privado mcp-auth. Escolha viewer para as 15 leituras ou operator para incluir a simulação local. A conta admin é recusada pelo servidor.

```sh
docker compose run --rm --no-deps provision-secrets mcp consulta-noc --role viewer
```

Para uma nova instalação com operador, use a mesma linha com o papel operator. Não crie os dois vínculos no mesmo volume. Para revogar, desative a conta no painel. Uma sessão encerrada ou expirada exige reinício do processo local. O launcher é `/root/premium-olt-manager/scripts/premium-olt-mcp`. Acesso ao Docker deve ficar restrito ao administrador da VPS. Não conceda acesso ao socket Docker a um cliente remoto. Configure somente clientes locais aprovados, sem envio automático do inventário para serviços de terceiros. A operação normal do painel independe do MCP.

| Ferramentas | Argumentos |
|---|---|
| list_olts | nenhum |
| get_olt_status, get_sync_status | olt_id |
| list_cards, list_gpon_ports | olt_id |
| list_authorized_onus, list_unauthorized_onus | olt_id |
| list_onu_models, list_speed_profiles, list_vlans | olt_id |
| get_onu_details, get_onu_state, get_onu_optical_power, get_onu_configuration | olt_id e serial |
| get_available_onu_ids | olt_id e pon |
| simulate_provisioning | todos os campos do plano da [API](API.md) |

A prévia pelo MCP não cria reserva, não substitui a conferência do operador e não altera a rede. Operações internas de sessão e auditoria usam o banco. Não existe ferramenta de SQL genérico, coleta sob demanda ou execução de texto. O teste `python3 -m unittest tests.test_mcp tests.test_deployment.DeploymentTests.test_mcp_subprocess -v` exercita protocolo, permissões e processo local com base descartável.

## Histórico de Rx

`get_onu_rx_history` (olt_id, serial, period: 24h, 7d, 30d, 90d ou 1y) é somente leitura e está disponível para leitor e operador. Total: 16 ferramentas para leitor e 17 para operador. Semântica em RETENCAO.md.
