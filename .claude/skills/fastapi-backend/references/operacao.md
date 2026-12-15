# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 18. ARQUITETURA DO SISTEMA

Preferencialmente utilizar:

- Python.
- FastAPI.
- React.
- TypeScript.
- PostgreSQL.
- SQLAlchemy.
- Alembic.
- Redis, caso necessário.
- Docker.
- Docker Compose.
- Nginx ou proxy reverso equivalente.
- WebSocket ou SSE.
- API REST documentada.

Avaliar compatibilidade e recursos disponíveis antes de instalar.

Utilizar versões estáveis, dependências fixadas e fontes oficiais.

O sistema final deverá funcionar independentemente do Codex.

Não depender de assinatura, API de inteligência artificial ou servidores externos para operação normal.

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

## 27. MCP PERSONALIZADO

Criar um servidor MCP local chamado premium-olt-mcp.

Ferramentas previstas:

- list_olts
- get_olt_status
- list_cards
- list_gpon_ports
- list_authorized_onus
- list_unauthorized_onus
- get_onu_details
- get_onu_state
- get_onu_optical_power
- list_onu_models
- list_speed_profiles
- list_vlans
- get_available_onu_ids
- get_onu_configuration
- simulate_provisioning
- get_sync_status

Utilizar preferencialmente o backend e seu controle de permissões, evitando conexões concorrentes desnecessárias diretamente com a OLT.

Não disponibilizar ferramenta de execução arbitrária de comandos SSH.

Não disponibilizar comandos de escrita no MCP inicial.

Criar MCP PostgreSQL somente leitura se houver necessidade real.

Não expor servidores MCP publicamente.
