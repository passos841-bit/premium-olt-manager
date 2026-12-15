# Estado do PREMIUM OLT MANAGER

## Fase 1 • 15/12/2026 UTC

Diagnóstico no host 011, Ubuntu 22.04.5, kernel 5.15.0-198-generic, 4 vCPU, RAM 9,7 GiB, swap 4 GiB, 21 GiB livres em 34 GiB. Python 3.10.12 e Node 22.23.4 disponíveis. Ausentes Docker, psql, pg_dump, React, FastAPI e Chrome. Nenhum serviço instalado ou interrompido.

Em /run/systemd/units constam invocações de ssh, pm2-root, cron, rsyslog, systemd-networkd, resolved, wg-quick@wg-amaro, ufw, snapd, multipathd, ModemManager, irqbalance e unattended-upgrades, entre outras. Isso não atesta o estado ou as portas atuais. O link de inicialização de wg-amaro existe. O namespace mostra apenas lo, PID 1 codex. systemctl, ss, ip, ping, SSH em BatchMode e criação de socket TCP local foram bloqueados. A resolução de pypi.org também falhou. ssh -G olt-amaro e o fingerprint de known_hosts conferem com o cadastro. Handshake, latência e acesso SSH atuais não foram confirmados.

Context7 consultado, OpenAI Developer Docs, codex_tui e codex_apps responderam. Playwright MCP respondeu com erro por Chrome ausente em /opt/google/chrome/chrome. Sem ferramenta de instalação de navegador no MCP. Perfil de execução protege .git e .agents contra escrita. Checkpoints em .local-history via scripts/git-local. As skills ficam em skills-local com instalador explícito em scripts/install-skills. Pendentes revalidar serviços, rede, permissões e dependências no host antes da implantação.

Documentação de referência extraída da especificação local, PERFIS-GPON.json com sete perfis em cada sentido, contrato de integração em docs/contract.md. As 14 skills com referências próprias passaram no quick_validate.py da skill-creator. Próxima etapa implementa o serviço, controles e fixtures sem depender da rede.

## Fase 2 • Backend e persistência local

Criados premium/{api,web,service,auth,db,inventory,sync,settings,backup}.py, migrações SQL, driver em premium/zte, testes em tests/ e templates.json. O backend usa FastAPI na implantação, adaptador transacional psycopg para PostgreSQL e sqlite3 para laboratório, sem ORM. CLI inicializada por `python3 -m premium init` em .state/local.sqlite3, permissão 0600. Nenhuma senha predefinida. CLI status retornou enabled=false, status=unknown, last_sync=null e last_known=0. Backup local criado e verificado.

`python3 -m unittest discover -v` executou 49 testes em 26,260 s, 48 passaram e um de PostgreSQL foi ignorado por ausência de banco de teste. Exercitados a API sem socket, login, CSRF, RBAC, revogação, bloqueio de comandos, recuperação, concorrência, backups, parsers e simulador. O teste inicial de recuperação respeitou o intervalo de coleta e foi ajustado para avançar o relógio de teste. O adaptador HTTP FastAPI ainda depende de instalação. A instalação local de fastapi via pip não obteve pacote na rede restrita. Nenhum serviço novo no host.

## Fase 3 • Integração em laboratório, aceite de campo bloqueado

scripts/diagnostico reúne leituras do host. O driver foi exercitado em pseudoterminal local e com transporte simulado. A fixture percorreu 16 portas, duas HGUs de referência e uma pendência sintética, isoladas da base do painel. Pendentes validar acesso de rede e formatos no firmware, importar clientes reais, comparar totais, modelos, portas, VLANs, perfis e alarmes. O comando show version permanece fora do executor. Não houve login remoto nem alteração na AMARO. O teste de socket devolveu EPERM antes de estabelecer conexão. Só preparar credenciais localmente quando houver acesso permitido e terminal seguro.

## Fase 4 • Interface

frontend/ contém 18 vistas em módulos ES e CSS responsivo, temas e ícones locais, sem bibliotecas remotas. A escolha de JavaScript nativo permitiu executar o painel em módulos sem o pacote React/TypeScript indisponível. O comando `node tests/frontend.test.mjs` passou 9 de 9 testes, incluindo renderização HTML de todas as páginas, filtros, paginação, exportação e dados vindos do simulador Python. Não houve avaliação visual real. O MCP não encontrou Chrome. A instalação de Chromium Headless Shell pelo Playwright falhou com EAI_AGAIN em cdn.playwright.dev. Testes de navegador em tests/browser.cjs e tests/serve_browser.py aguardam dependências e permissão para abrir localhost.

## Fase 5 • Simulação e segurança

Três variantes versionadas, validação e reconstrução da prévia com parsers, nomes restritos, revisão pelo operador e reserva local de cinco minutos. IDs e seriais em uso são bloqueados. Não existe caminho de execução real. Ajustes posteriores à revisão independente distinguiram falha de transporte confirmada de estado desconhecido, tornaram o cadastro e sua auditoria atômicos e corrigiram a rotação de conjuntos inválidos. Falhas de gravação de estado podem ficar em memória até a recuperação do banco e se perder num reinício. A suíte ZTE isolada chegou a 26 testes aprovados.

## Fase 6 • premium-olt-mcp

Implementados transporte stdio em premium/mcp.py e launcher local scripts/premium-olt-mcp. Três testes de integração em tests/test_mcp.py passaram. Verificadas as 16 ferramentas de operador, 15 de leitor, rejeição de nomes e argumentos extras, handshake e ausência de SSH e reserva pelo MCP. Não foi criado acesso SQL direto por ferramenta MCP. Nenhum registro em serviço externo.
