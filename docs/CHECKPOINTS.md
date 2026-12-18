# Correspondência dos checkpoints

A história local (`.local-history`, checkpoints feitos com `scripts/git-local`) foi **preservada integralmente** no
ambiente de origem. Esta cópia publicada foi sanitizada: IPs públicos e de VPN, endereço de gerenciamento e impressão
digital da OLT, usuário SSH e serials reais de ONU foram trocados por valores fictícios em todos os commits (arquivos e
mensagens). Por isso os hashes mudaram; autor, data, ordem, arquivos e mensagens são os mesmos. Autoria pela mensagem:
commits com o trailer `Co-Authored-By: Claude` foram feitos pelo Claude; os demais, pelo Codex.

A primeira publicação (18/12/2026) foi substituída por esta, depois de uma segunda sanitização; os hashes da primeira
não valem mais. O checkpoint operacional `2310917` é o de número 33.

| # | Checkpoint original | Commit publicado | Data | Autoria | Assunto |
|---|---|---|---|---|---|
| 1 | `57a02d7` | `2650e27` | 2026-12-15 | Codex | Fase 1 - registrar diagnóstico, contrato, referências históricas e 14 skills |
| 2 | `4cf555d` | `3fd161f` | 2026-12-15 | Codex | Fase 2 - autenticação, dados transacionais, API, driver ZTE, simulador e testes |
| 3 | `bafa236` | `fe2d74a` | 2026-12-15 | Codex | Fase 3 - diagnóstico de campo e limites da integração simulada |
| 4 | `a9685c6` | `5661867` | 2026-12-15 | Codex | Fase 4 - painel NOC em português, filtros, gráficos e testes da interface |
| 5 | `3f21052` | `abcab44` | 2026-12-15 | Codex | Fase 5 - validar prévias, preservar dados sob falha e reforçar simulação |
| 6 | `6952580` | `f2d63b4` | 2026-12-15 | Codex | Fase 6 - MCP privado com 16 consultas e prévia sem reserva |
| 7 | `456939a` | `e413118` | 2026-12-15 | Claude | Corrige coleta SSH da AMARO: KEX group14-sha256, parsers TCONT/baseinfo e prompt após paginador |
| 8 | `c1e1876` | `1c397c0` | 2026-12-15 | Claude | Coleta óptica em lote, ciclos de estado e óptico separados, medição de impacto e validação com dados reais |
| 9 | `309cdf9` | `b476f2e` | 2026-12-15 | Claude | Histórico de potência Rx em camadas, gráficos por ONU e testes PostgreSQL |
| 10 | `89b00a0` | `2aa230e` | 2026-12-15 | Claude | Conferência pós-queda: integridade confirmada e correção no servidor de teste com cópia real |
| 11 | `2c2dc77` | `035bbb4` | 2026-12-16 | Claude | Fase 17: autorização segura de ONUs novas, somente simulador |
| 12 | `a191ce7` | `580796b` | 2026-12-16 | Claude | Fase 18: descoberta validada na AMARO em somente leitura e trava de sessão entre processos |
| 13 | `f75b63d` | `93886ab` | 2026-12-16 | Claude | Fase 19 (preparação): candidatas e backup individual, sem alteração na OLT |
| 14 | `30fc917` | `a86156f` | 2026-12-16 | Claude | Fase 20: reprovisionamento individual em simulação, com backup, liberação temporária e retomada |
| 15 | `b32f970` | `25ab942` | 2026-12-16 | Claude | Corrige falha de comunicação no backup individual: prazo das rotas que leem a OLT |
| 16 | `6dee2c8` | `717c3f1` | 2026-12-16 | Claude | Reprovisionamento: leitura em segundo plano com progresso e detecção de painel desatualizado |
| 17 | `ba24128` | `528581b` | 2026-12-16 | Claude | Fase 21: canal de escrita controlada, fechado em produção, testado apenas em simulação |
| 18 | `ea815e0` | `4e8c758` | 2026-12-16 | Claude | Fase 22: revisão operacional, alvo único de escrita, correção do paginador e roteiro da copa.1 |
| 19 | `f0b18b8` | `439e0e8` | 2026-12-16 | Claude | Fase 22: descoberta e prova de preservação no reprovisionamento pelo painel |
| 20 | `e28e05f` | `fbef4ad` | 2026-12-16 | Claude | Fase 23: habilitação controlada de escrita para a ONU de teste, preparada e desativada |
| 21 | `bab00cc` | `6b02de3` | 2026-12-16 | Claude | Fase 24: preparação operacional; aceita o aviso de configure terminal |
| 22 | `717d525` | `c053c95` | 2026-12-16 | Claude | Corrige o reconhecimento da resposta real da C300 a configure terminal |
| 23 | `6efe7ac` | `659b26e` | 2026-12-16 | Claude | Prompts reais da C300 no canal de escrita; prepara a segunda tentativa |
| 24 | `dce2101` | `b33a776` | 2026-12-16 | Claude | Respostas reais do teste manual da copa.1: sucesso, sincronização OMCI e encerramento sem salvar |
| 25 | `0e5b457` | `a9cb56a` | 2026-12-16 | Claude | Espera a sincronização OMCI antes das linhas de serviço |
| 26 | `d51a336` | `96eab65` | 2026-12-16 | Claude | Modo operacional real: operações em qualquer ONU pelo navegador |
| 27 | `6137df1` | `471f6d8` | 2026-12-16 | Claude | Desempenho: operação lê só a ONU escolhida e tem prioridade sobre a coleta |
| 28 | `a172120` | `dde03ad` | 2026-12-16 | Claude | Desautorizar passa a ser exclusão definitiva da ONU |
| 29 | `9d39bf0` | `0ec4da2` | 2026-12-16 | Claude | Recuperação da autorização de HGU recusada com 63865-GPONRM |
| 30 | `91b28d9` | `f34fbae` | 2026-12-16 | Claude | Reprovisionar usa a recuperação do 63865 e atualiza o cadastro |
| 31 | `79393d3` | `0dd7894` | 2026-12-16 | Claude | Atualização imediata das telas, validação óptica e leitura mínima para renomear e reiniciar |
| 32 | `e1b4c6c` | `6b88572` | 2026-12-16 | Claude | Documenta quais operações geram backup individual |
| 33 | `2310917` | `fd41c5c` | 2026-12-16 | Claude | Acesso externo por olt.quicks.cc mantendo as proteções |
| 34 | `4b61b5d` | `90c8875` | 2026-12-18 | Claude | Prepara a publicação: gitignore completo, .env.example fictício, versão 1.0.0, auditoria e guia de publicação |
| 35 | `1d9b848` | `a0670b8` | 2026-12-18 | Claude | Registra a preparação da publicação no status |
| 36 | `0f1b646` | `758b407` | 2026-12-18 | Claude | Identidade da OLT em configuração local: host, porta, usuário e impressão digital fora do código |
