# API REST privada

Origem HTTPS do painel. O contrato dos objetos está em [contract.md](contract.md) e frontend/types.d.ts. Não há API pública nem dependência de CDN. Em requisições POST use application/json, até 16 KiB, na mesma origem. A sessão é um cookie HttpOnly, Secure, SameSite=Strict restrito ao host. Depois de login, obtenha csrf no JSON da sessão e envie o valor em X-CSRF-Token em cada POST. Não envie segredos em URLs.

| Método e caminho | Papel mínimo | Entrada | Resposta |
|---|---|---|---|
| GET /health | local | nenhuma | ready e read_only, ou 503 |
| POST /api/login | local | username e password | username, role, csrf, read_only |
| GET /api/me | viewer | cookie de sessão | identidade, função e csrf |
| POST /api/logout | viewer | objeto vazio | sessão revogada |
| GET /api/overview | viewer | nenhuma | catálogos, estados, alarmes, amostras, templates e indicador simulated |
| GET /api/history | viewer | query olt_id e serial | até 1000 eventos da ONU |
| GET /api/rx | viewer | query olt_id, serial e period (24h, 7d, 30d, 90d, 1y) | pontos (média, mín., máx.), eventos, interrupções, gap_seconds e rx_limit. Ver RETENCAO.md |
| GET /api/storage | admin | nenhuma | linhas e bytes do histórico, crescimento e estimativa |
| GET /api/available | viewer | query olt_id e pon | ids livres, lista vazia em estado incerto |
| POST /api/sync | operator | olt_id | coleta aceita para execução em segundo plano |
| POST /api/simulate | operator | objeto plan completo | commands, message, read_only e reserva local |
| POST /api/discover | operator | olt_id | busca avulsa de pendências (um comando de leitura) |
| GET /api/options | operator | olt_id e pon | IDs livres, modelos e combinações em uso, VLANs e perfis |
| GET /api/operations, /api/operation | operator | nenhuma ou op_id | autorizações e detalhe com comandos e auditoria |
| POST /api/draft | operator | plano completo | prévia com reserva por 5 minutos |
| POST /api/approve | admin | op_id, serial, commands_hash, password, accept_warnings | confirmação após leitura da OLT |
| POST /api/run_simulation | admin | op_id | exige liberação; devolve tarefa; 409 com READ_ONLY=true |
| POST /api/check, /api/cancel | operator | op_id | verificação por leitura, cancelamento |
| POST /api/resolve, /api/attest | admin | op_id e note | encerra falha parcial, registra conferência humana |
| GET /api/replacements, /api/replacement | admin | nenhuma ou op_id | reprovisionamentos e detalhe |
| POST /api/replace_start | admin | olt_id, serial, pon, onu_id | inicia backup e prévia em segundo plano; devolve a tarefa |
| GET /api/replacement_job, /api/replacement_jobs | admin | job_id ou nenhuma | progresso e leituras em andamento |
| POST /api/replace_confirm | admin | op_id, serial, onu_id, commands_hash, password, accept_outage | confirmação ou retomada |
| POST /api/replace_run | admin | op_id | exige liberação; devolve tarefa; 409 com READ_ONLY=true |
| POST /api/replace_verify, /api/replace_cancel | admin | op_id | leitura de conferência, cancelamento |
| POST /api/replace_resolve | admin | op_id e note | encerra pendência |
| GET /api/users | admin | nenhuma | contas sem hashes |
| POST /api/users | admin | username, password e role | confirmação |
| POST /api/disable | admin | username | desativação e revogação |
| POST /api/olts | admin | cadastro completo conforme Device | confirmação do cadastro local |
| GET /api/audit | admin | nenhuma | últimos 200 registros |

O overview entrega arrays por recurso com olt_id, até 200 eventos por categoria e equipamento, alarmes abertos e até 200 resolvidos por OLT. A lista backups só é preenchida para admin. Os campos last_sync, updated_at, config_at e optical_at possuem significados distintos. present=false indica um registro retido depois de ausência em coleta completa. O campo stale marca incerteza do estado atual. Em falha não coloque valores artificiais no lugar de campos nulos.

Uma consulta de IDs tem a forma `GET /api/available?olt_id=amaro&pon=1%2F8%2F1`. O plano de simulação inclui os campos abaixo, exemplificados somente para os testes sintéticos.

```json
{
  "olt_id": "amaro", "rack": 1, "shelf": 1, "slot": 8, "pon": "1/8/1", "onu_id": 1,
  "serial": "TEST00000001", "model": "HGU-MITRA/ASKY", "template": "veip-v1",
  "name": "Laboratorio", "description": "none", "user_vlan": 10, "vlan": 10,
  "upload": "SMARTOLT-1G-UP", "download": "SMARTOLT-1G-DOWN"
}
```

Os erros da aplicação retornam detail. 400 indica JSON inválido, 401 sessão ausente, 403 papel ou origem recusados, 409 conflito de estado, 413 tamanho excessivo, 415 tipo de mídia, 422 parâmetros, 429 limite de tentativas e 503 falha de banco. Métodos ausentes não são executáveis. A especificação OpenAPI não é exposta no servidor. O catálogo das rotas está em premium/api.py.
