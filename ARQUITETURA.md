# Arquitetura e decisões

## Fluxo

```text
Estação do operador
  └─ túnel SSH administrativo → 127.0.0.1:8443 → HTTPS FastAPI + painel estático
                                              ├─ serviço → PostgreSQL em rede interna
                                              └─ agenda → fila por destino → OpenSSH → WireGuard → ZTE
MCP local por stdio → serviço com sessão → inventário no PostgreSQL
Backup periódico → pg_dump + exportações → volume local privado
```

O navegador recebe módulos ES, CSS, SVG e fontes locais do sistema. Os tipos de transporte estão em frontend/types.d.ts. Foi escolhido JavaScript nativo com anotações JSDoc porque o ambiente não tinha React, compilador TypeScript nem acesso ao registro npm. A interface consulta /api/overview a cada 30 segundos enquanto ativa e protege formulários abertos. A consulta do navegador não inicia SSH. Não há SSE, WebSocket ou atualização instantânea da rede.

FastAPI serve o painel e encaminha as rotas ao mesmo serviço testado diretamente. As tarefas bloqueantes rodam fora do laço assíncrono. Um único processo Uvicorn mantém a agenda e as travas locais de equipamentos. Não escalar horizontalmente antes de introduzir eleição de coletor e trava distribuída. A fila SSH é FIFO por destino e existem até duas coletas em paralelo. Não há Redis nem proxy adicional.

## Banco e consistência

Em produção a camada premium/db.py usa psycopg e transações PostgreSQL. SQLite serve ao laboratório. As migrações SQL em premium/migrations têm ordem e SHA-256 conferidos em schema_changes. Criar uma nova migração para evoluir o esquema. O adaptador só aceita sentenças simples separadas por ponto e vírgula. A opção por SQL direto permite testar o núcleo com o sqlite3 disponível. SQLAlchemy e Alembic não são usados.

- accounts, sessions e attempts representam contas, revogação e controle de tentativas.
- olts guarda por identificador o cadastro, o catálogo, a última tentativa, o cursor e a última coleta válida. O mesmo host e porta não podem ser recadastrados. A troca de identidade exige um fluxo administrativo separado.
- onus tem chave por OLT e serial, posição ativa única e último conjunto de campos reconhecidos. O campo seen separa ausência confirmada em coleta completa de perda de comunicação. Registros ausentes ficam retidos para reconciliação e ficam fora dos totais da última coleta. O identificador anterior continua conservadoramente ocupado.
- history grava mudanças de estado, disponibilidade e potência. alarms abre e resolve ocorrências distintas. Não há descarte automático do histórico. Acompanhar consumo de disco.
- reservations arbitra ID e serial por cinco minutos. A transação usa pg_advisory_xact_lock ou BEGIN IMMEDIATE no laboratório. A mesma trava protege a importação e a revalidação da reserva. audit guarda metadados de ação.
- Uma falha no lote cancela o merge. O estado anterior pode ser consultado por last_state e last_sync. Se nem a falha puder ser gravada, o agendador tenta persistir esse aviso na próxima passagem. Um reinício pode perder o aviso em memória.

## Coleta

1. O agendador examina os cadastros habilitados a cada 15 s. O intervalo inicial é 900 s, ajustável entre 300 e 86400 s. Uma solicitação manual respeita o mesmo limite.
2. A sessão autentica via PTY, verifica o prompt e entra em enable quando necessário. A execução aceita apenas as leituras do driver. O tempo mínimo entre envios é 0,5 s. Uma consulta interrompida pode ter uma repetição em nova sessão.
3. A coleta valida placas, modelos, perfis, pendências e portas. Cruza registros da interface, baseinfo e state. Portas desligadas sem ONUs não recebem consultas individuais nem alterações.
4. São consultados os detalhes de até cinco ONUs por ciclo, em rodízio. A potência é lida apenas quando working. Na referência de 279 ONUs, uma volta exige 56 ciclos, cerca de 14 horas com o intervalo inicial, mais a duração das coletas. A data de estado não substitui a data óptica. O sinal pode estar desatualizado. Não se presume modelo físico, perfil 1G ou autenticação PPPoE.
5. O catálogo de VLANs é extraído em memória de show running-config ao iniciar e ao retornar ao começo do rodízio. A configuração completa não é serializada. Os mapeamentos dos serviços conservam user-vlan e VLAN da rede. O uso efetivo vai sendo identificado durante o rodízio.
6. Falha explícita de transporte resulta em offline. Erro de parsing, chave, autenticação, resposta truncada ou cadastro resulta em unknown. Um sucesso com mais de dois intervalos deixa de atestar disponibilidade.
7. Novas OLTs usam catálogos e limites próprios. A topologia distingue rack do caminho shelf/slot/porta. A versão atual rejeita duas portas que colidam nesse caminho. Só o formato C300 com autenticação de ONU por SN faz parte do driver inicial. Não há suporte validado para outros fabricantes.

Os limites locais iniciais de −27 dBm e queda de 3 dB, capacidade de 128 IDs por PON e classe ainda desconhecida são parâmetros de implantação. Devem ser revisados por OLT conforme o plano óptico. O alerta de queda compara a recepção da ONU com a medição anterior. Os dados não acionam correção automática. Os templates são versões comuns do driver C300, com sugestões aprendidas das combinações observadas na própria OLT, priorizando a PON selecionada.

## Histórico de potência Rx

Camadas bruta, horária, diária e de eventos, consolidadas pelo agendador sem acesso à OLT (migração 003, premium/retention.py). Decisões e medições em RETENCAO.md.
