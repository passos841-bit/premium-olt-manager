# ESTADO ATUAL • 16/12/2026 • MODO OPERACIONAL (leia esta seção; o restante é histórico)

- Painel escreve na OLT AMARO (`READ_ONLY=false`, `PREMIUM_WRITE_OLTS=amaro`, persistente). Desligar: `READ_ONLY=true docker compose up -d --no-deps panel`.
- Operações iniciadas pelo administrador no navegador. Sem `write`.
- 16/12 publicado em https://olt.quicks.cc (health 200, login renderiza, API sem sessão 401). Falta o administrador entrar pelo domínio. Beacon do Cloudflare Web Analytics é bloqueado pela CSP (esperado).
- 16/12 validadas na OLT real pelo administrador: desautorizar, descoberta, autorizar, recuperar VEIP, reprovisionar, reiniciar, renomear (navegação confirmada). Velocidade: testar depois. ONU Rx +8.164 (leitura logo após reprovisionar; resposta bruta não guardada) fica só na auditoria; histórico sem valores inválidos.
- 16/12 copa.1 autorizada com sucesso; administrador confirmou navegação no local (encerra a pendência abaixo). Reprovisionar ganhou a mesma recuperação; pré-voo por leitura ok; falta o teste real pelo administrador.
- 16/12 autorização nova da copa.1 (1/8/16:1) parou no comando 17 (63865). Leituras: working, OMCC enable, VEIP number 0, falta só o switchport-bind. Outras HGUs: GPT2742 declaram VEIP 1; RTF8225VW declaram 0 (logo 0 não é conclusivo); Config state fail em todas as amostradas. Recuperar VEIP publicado; aguarda o administrador. Pendente: confirmar navegação no local.
- Desautorizar = exclusão definitiva (16/12, pedido do administrador). Restaurar existe só para operações anteriores com backup e para autorização interrompida.
- Desempenho (16/12 21:20 UTC): a operação lê só a porta e o ID escolhidos; backup individual em 5,7 s (antes 128 s na prévia). Sem leitura do running-config completo nem das outras portas; a prova de preservação é só da porta. Operação do administrador interrompe a coleta automática. copa.1 com o `switchport-bind` presente; d26ec6a3 encerrada pelo administrador.
- Backup diário automático é do banco do painel (inclui os backups individuais), não da configuração da OLT.
- **Não observado na C300:** pergunta do `reboot`; resposta a alteração de nome/velocidade; digitação das duas linhas `security-mgmt` (>80 colunas, 38 ONUs `flow`). Resposta inesperada interrompe e fica na auditoria; corrigir pontualmente.
- Retomada do trabalho: `python3 -m unittest discover -v; node --test tests/frontend.test.mjs; docker compose up -d`.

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

## Fase 7 • Retomada pelo Claude • 15/12/2026

Revisão: 65 testes Python (1 de PostgreSQL ignorado) e 9 de 9 testes frontend aprovados. 14 skills presentes em .claude/skills e skills-local. VPN conferida em leitura: wg-amaro 10.99.0.1/30 ativa, ping a 192.0.2.10 com 2/2 respostas e média de 1,417 ms. Nenhum login na OLT, nenhuma escrita, nenhuma alteração de rede ou serviço.

Dependências verificadas no PyPI: fastapi==0.168.1 e uvicorn==0.57.0 não existiam, e o build Docker teria falhado. Corrigidos para fastapi==0.162.5 e uvicorn==0.54.0, as últimas publicadas. psycopg 3.3.10, pexpect 4.9.0, ptyprocess 0.7.0 e PyYAML 6.0.3 conferem. Instalação isolada em diretório temporário, sem tocar o Python do sistema: pip install sem erro e 65 testes aprovados com as dependências reais. Smoke test do adaptador FastAPI com TestClient em SQLite temporário e simulador: /health 200, cabeçalhos CSP presentes, index 200, Host inválido rejeitado com 400.

Não verificado: tag python:3.13.18-slim-trixie e pacote postgresql-client-17 (exigem Docker/rede de imagens); python3-venv ausente no host; Chrome/Chromium ausente (testes visuais pendentes).

Pendente de aprovação do responsável (infraestrutura): instalar Docker Engine e Compose pelo repositório oficial Ubuntu da Docker; instalar python3-venv; instalar Chromium para o Playwright. Em seguida: PostgreSQL via compose, testes visuais, HTTPS em 127.0.0.1:8443, cadastro seguro de credenciais da OLT com entrada sem eco e importação somente leitura.

Comando de retomada: `cd /root/premium-olt-manager && python3 -m unittest discover -v && node tests/frontend.test.mjs`

## Fase 8 • Instalação aprovada • 15/12/2026

Aprovado pelo responsável: Docker, Compose, python3-venv e Chromium. Antes: backup de iptables, ip6tables e sysctl em .state/pre-docker/ (ip_forward=0, todas as políticas ACCEPT, nada encaminhado). Instalados Docker Engine 29.10.2 e Compose v5.8.1 pelo repositório oficial (jammy), python3-venv e Google Chrome 159.0.8154.58 em /opt/google/chrome/chrome via Playwright.

Efeitos colaterais do Docker: FORWARD passou a DROP com cadeias DOCKER-USER e DOCKER-FORWARD, e ip_forward=1. Reversão: restaurar .state/pre-docker/iptables.rules e sysctl. Verificado depois: wg-amaro com handshake, ping à OLT 0% de perda (média 1,85 ms), portas 55291, 8484 e 5454 ativas. A porta 55291 também continua escutando. Nenhuma alteração na OLT, MikroTik ou firewall manual.

Próximo: validar compose.yaml (`docker compose config`), build da imagem, PostgreSQL interno, testes visuais.

## Fase 9 • Pilha em loopback e testes visuais • 15/12/2026

`docker compose build` concluiu (fastapi 0.162.5, uvicorn 0.54.0, pip check ok). UID do postgres 999 conferido. `docker compose up -d db panel backup` subiu: prepare saiu com 0, db, panel e backup saudáveis. Painel publicado só em 127.0.0.1:8443 (`/health` 200 por HTTPS), db apenas em rede interna. Certificado auto-assinado válido até 15/12/2027, SHA-256 CB:0B:7A:EE:D2:5A:E1:00:9D:41:70:10:E5:59:94:5B:27:C8:9B:B7:4A:C7:D5:31:5B:BC:DC:4B:5A:DC:BE:9E (conferir por canal independente). `premium status`: AMARO enabled=false, sem coleta.

Rede: do contêiner panel um connect TCP na porta 22 de 192.0.2.10 retornou 0 (apenas conexão, sem autenticação). Handshake wg-amaro recente, ping 1,35 ms, portas 55291, 8484, 5454, 80 e 443 intactas.

Navegador: o MCP Playwright não abre o Chrome como root sem sandbox, e a configuração do MCP não foi alterada. tests/browser.cjs agora usa channel chrome e desliga o sandbox só quando root. `node tests/browser.cjs` validou 18 páginas, simulação e navegação móvel contra o servidor de laboratório (screenshots em artifacts/). Não é teste do painel real com dados.

Pendente (exige o responsável): criar o admin (`docker compose exec panel python -m premium admin administrador`, senha em TTY sem eco), cadastrar credenciais da OLT com `scripts/enroll-amaro`, habilitar coleta somente leitura, importar e comparar as 279 ONUs, testar backup/restauração no PostgreSQL, registrar o MCP.

## Fase 10 • Falha no vínculo da OLT • 15/12/2026

`scripts/enroll-amaro` recusou o vínculo ("Vínculo recusado"). Diagnóstico sem senhas: known_hosts do host com 1 linha ssh-rsa e fingerprint igual ao pin; no container, banco, lookup, pin, `ssh-keygen -F`, permissões do volume devices (0700, UID 10001) e criação de diretório temporário funcionam. Volume devices segue vazio, AMARO enabled=false. Causa provável: `premium.__main__.prompt` exige stdin com TTY e o `except` de premium/enroll.py converte qualquer erro na mensagem genérica; execução pelo prefixo `!` do Claude Code não fornece TTY. Rodar em sessão SSH interativa da VPS (ssh -p 55291 …) e repetir. Mudança sugerida e não aplicada: mostrar o tipo da exceção na mensagem.

Atualização da Fase 10: premium/enroll.py passa a exibir só o nome da classe da exceção (nunca a mensagem). Imagem reconstruída; os contêineres panel, db e backup em execução não foram recriados e seguem na imagem anterior até a próxima subida. Sem TTY o vínculo retornou "Vínculo recusado (PermissionError)", o que confirma a causa: falta de terminal interativo. 65 testes aprovados.

## Fase 11 • Vínculo validado, MCP registrado • 15/12/2026

Vínculo da AMARO validado só por metadados: volume devices/amaro com known_hosts, identity.json, login e enable, todos 0600, UID 10001, dir 0700; auditoria `device.enrolled` (actor cli). Conteúdo dos segredos não lido. READ_ONLY=true mantido. AMARO segue enabled=false, sem coleta, last_known=0.

Bloqueio: não existe conta em `accounts` (admin nunca criado). Habilitar a coleta passa por `Service.save` com papel admin e exige login no painel; a senha precisa de TTY sem eco, que a sessão do Claude não oferece. Nenhuma conexão à OLT foi feita nesta fase.

MCP: criado token de leitor `claude-mcp` (role viewer) em mcp-auth via `provision-secrets mcp`. `.mcp.json` na raiz registra premium-olt-mcp (scripts/premium-olt-mcp, stdio). Handshake e tools/list conferidos: 15 ferramentas de leitura, nenhuma de escrita. Regressão: 65 testes Python (1 ignorado) e testes frontend aprovados.

Retomada (em sessão SSH interativa da VPS, não pelo prefixo `!`):
1. `cd /root/premium-olt-manager && docker compose up -d panel` (recria com a imagem nova)
2. `docker compose exec panel python -m premium admin administrador`
3. Entrar em https://127.0.0.1:8443 (túnel SSH), Equipamentos > AMARO > habilitar coleta, solicitar sincronização.
4. `docker compose exec panel python -m premium status` e `compare` contra as 279 ONUs históricas.

## Fase 12 • Falha ao criar o admin • 15/12/2026

Investigação sem credenciais: `auth._hash` (scrypt 128 MiB) funciona no contêiner, e o INSERT em `accounts` com auditoria funciona no Postgres (sonda com rollback, nada gravado). A falha está na CLI: `premium/__main__.py` convertia PermissionError (sem TTY), ValueError (senha < 14 caracteres ou divergente) e DatabaseError na mesma mensagem genérica. Causa mais provável: senha com menos de 14 caracteres, só rejeitada depois da confirmação. Correções: validação imediata de 14 a 128 caracteres, mensagem de divergência e nome da classe da exceção. tests/test_cli_admin.py cobre os dois casos. 67 testes aprovados (1 ignorado). Imagem reconstruída, panel e backup recriados, 7 volumes preservados, db intocado, /health ready e read_only. AMARO segue enabled=false; accounts só tem claude-mcp.

Retomada: `docker compose exec panel python -m premium admin administrador` em TTY (senha de 14 a 128 caracteres).

## Fase 13 • Coleta da AMARO corrigida e ONUs importadas • 15/12/2026

Sintoma: Sincronizar mostrava "Coleta interrompida. Verifique autenticação, chave e prompt da CLI." (mensagem genérica de premium/sync.py). Diagnóstico de dentro do contêiner, sem expor segredos: chave RSA, fingerprint, aes128-cbc e ssh-rsa estavam corretos; credenciais, permissões do volume e enable também (login e enable chegaram a ZXAN#). Houve quatro causas reais, nenhuma de credencial:
1. KEX: o OpenSSH 10 negociava diffie-hellman-group16-sha512 (DH 4096 bits). A CPU da C300 leva ~16 s, contra ~3 s no group14-sha256, e o driver desistia em 12 s antes do prompt de senha. Correção em premium/zte/driver.py: `-oKexAlgorithms=diffie-hellman-group14-sha256` apenas para legacy (sem SHA-1 nem group1) e espera do handshake de max(20, 2×timeout).
2. Parser de `show gpon profile tcont`: o firmware V4.8 traz 6 colunas (PRIORITY e WEIGHT N/A). Agora usa as 4 conhecidas.
3. `show gpon onu baseinfo`: a coluna Type tem 12 caracteres e modelos como HGU-MITRA/ASKY quebram em duas linhas (continuação pode vir na coluna 0 ou após linha em branco). Linhas de continuação são reunidas.
4. Paginador: quando a última página termina no `--More--`, a OLT apaga com `␣\b…` e imprime ZXAN# na mesma linha; o prompt não era reconhecido (timeout na porta 1/8/5). Os apagamentos são normalizados.

Validação: coleta real somente de leitura (comandos da lista permitida), 279 ONUs, 16 portas, 7 placas, 17 VLANs, 0 pendentes; status online; `premium compare`: 279 históricas = 279 observadas, 0 diferenças de PON ou modelo, estados working 234, LOS 18, DyingGasp 27, portas 11 a 15 disabled. READ_ONLY=true mantido. Volumes preservados (só panel e backup recriados), db intocado. Nenhuma alteração na OLT, MikroTik ou VPN. Testes de regressão acrescentados em tests/test_zte_driver.py e tests/test_zte_parsers.py.

Observação: tentativas de login reais nesta fase foram poucas e sequenciais (sem falha de autenticação). A coleta automática continua respeitando o intervalo de 900 s.

Retomada: `cd /root/premium-olt-manager && python3 -m unittest discover -v && node tests/frontend.test.mjs && docker compose exec panel python -m premium status`

## Fase 14 • Coleta óptica em lote, ciclos separados e validação com dados reais • 15/12/2026

O responsável validou o painel no navegador: 279 ONUs, 234 online, 45 offline (18 LOS e 27 DyingGasp) e totais por porta iguais ao histórico. READ_ONLY=true mantido. Nenhuma escrita na OLT, MikroTik, VPN ou clientes. Banco preservado (backup verificado antes da migração 002).

**1. Comando em lote.** `show pon power onu-rx gpon-olt_X` (somente leitura) foi testado em uma porta pequena (1/8/6, 2,4 s) e na maior (1/8/1, 52 ONUs, 13,2 s) e devolve o Rx de todas as ONUs da porta, com `N/A` para ONUs fora de operação. `show pon power attenuation gpon-olt_X` foi recusado pela CLI (sem efeito). O novo comando entrou no executor como correspondência integral, por porta. Só traz ONU Rx. TX, Rx da OLT e atenuações continuam por ONU. Rx em lote contra individual em 22 ONUs: diferença máxima de 0,146 dB (leituras em horários diferentes). Detalhes em COMANDOS-ZTE.md.

**2. Impacto medido, antes de mexer em frequência.** Por ONU, 3 comandos de detalhe ≈1,7 s (óptico ≈1,0 s). Ciclo de estado: 43 comandos, 27 s. Ciclo óptico (estrutura, Rx de todas as portas e 15 ONUs de detalhe): 97 comandos, 117 s. Com 900 s e 1800 s, a sessão ocupa cerca de 8% do tempo (144 s a cada 30 min), uma sessão por vez, sem concorrência. Antes eram ≈4,9%, mas só 5 ONUs de detalhe por ciclo e Rx de cada ONU a cada ≈14 h. Agora todas as ONUs têm Rx a cada 30 min. Cada ciclo é gravado na tabela `runs` (migração 002) e aparece no painel com média, comandos e ocupação em 24 h. Não aumentei nenhuma frequência.

**3. Estado e óptico separados.** `interval` (estado, 900 s, mín. 300) e `optical_interval` (óptico e detalhes, 1800 s, mín. 600), por OLT e editáveis no cadastro. Confirmado em produção: o ciclo de estado automático das 20:21 rodou sozinho (27 s) sem alterar `last_optical` nem o rodízio.

**4. Progresso.** Painel (dashboard), API (`olts[].progress` e `impact`) e MCP (`get_sync_status`) mostram detalhes lidos/total, pendentes, estimativa e cobertura de Rx. A importação única dos 249 detalhes restantes foi feita em 2 sessões sequenciais (≈310 s cada, ≈1,7 s por ONU) para permitir a validação, e já consta na tabela `runs` (elevam a média óptica das primeiras 24 h). Sem ela, o rodízio levaria ≈8,5 h.

**5. Sinal.** `signal_class` calculada no servidor: normal, crítico (Rx ≤ limite ou LOS), não consultado (working sem leitura) e indisponível (DyingGasp, offline, sem coleta atual). Dados reais: 226 normal, 26 crítico (17 LOS e 9 working abaixo de -27 dBm), 0 não consultado, 27 indisponível. Os alarmes `signal` e `degradation` passam a usar o Rx em lote.

**6. Validação dos dados reais** (`docker compose exec panel python -m premium validate`, sem nomes nem seriais no relatório). 279/279 com detalhe. Modelos 231, 30, 12, 3, 1, 1, 1, iguais ao histórico. VLANs de rede em uso 10, 908 e 1107 a 1112. Perfis SMARTOLT-1G (272), 200M (4), 300M (2) e 400M (1), todos existentes no catálogo e no sentido correto. Templates veip-v1 241, flow-v1 37 e flow-1ge-v1 1. Um serviço por ONU. Aprovado, sem problemas estruturais. Aviso: 14 posições com nome repetido em mais de uma ONU, a conferir pelo responsável (podem ser o mesmo cliente com duas ONUs). `premium compare`: 279 = 279, 0 diferenças de PON ou modelo.

**7. Telas.** `node tests/browser.cjs` (fixtures): 18 telas aprovadas. `tests/browser_real.cjs` com cópia local temporária do inventário real, sem senha nem conta real (apagada depois): 18 telas sem erro de console nem texto inválido (`undefined`, `NaN`, `[object Object]`), ONUs 279, portas 16, modelos 18, VLANs 17, perfis 14, alarmes 53, filtros de estado e sinal com totais corretos, CSV com 279 linhas, formulário com `optical_interval`, modo móvel. Único aviso do Chrome: cancelamento do corpo do 401 inicial de `/api/me`, filtrado no teste por ser esperado.

**8. MCP com dados reais** (launcher oficial, token de leitor): 15 ferramentas, todas readOnlyHint, sem simulate_provisioning para o leitor; 279 ONUs, 16 portas, 7 placas, 17 VLANs, 14 perfis, 18 modelos, 0 pendentes; sinal por classe correto; recusa de `sync`, `ssh`, argumentos extras, serial e olt_id inválidos.

**9. Provisionamento só em simulação** com o catálogo real (pendência sintética em cópia em memória, banco e auditoria inalterados): veip-v1 (17 comandos), flow-v1 (26) e flow-1ge-v1 (23). Os 66 comandos de prévia foram recusados pelo executor, nenhuma conexão aberta. 12 recusas corretas (ID ocupado, serial duplicado ou de referência, VLAN não configurada, perfil inexistente ou no sentido errado, modelo desconhecido, ONT-1GE com flow-v1, porta desativada, sem pendência, template inexistente, inventário desatualizado).

**Testes.** 84 testes Python (1 de PostgreSQL ignorado) e 11 de 11 do frontend. Novos: tests/test_cycles.py (14), fixtures reais de rx_power, baseinfo, TCONT e prompt do paginador.

**Pendências.** Conferir os 14 nomes repetidos. Rodar o teste de PostgreSQL de integração (ignorado). Acompanhar a média real dos ciclos após 24 h sem a importação única antes de qualquer mudança de frequência. O histórico gráfico de Rx ainda só recebe as leituras individuais (o lote não grava série).

Comando de retomada: `cd /root/premium-olt-manager && python3 -m unittest discover -v && node tests/frontend.test.mjs && docker compose exec panel python -m premium status && docker compose exec panel python -m premium validate`

## Fase 15 • Histórico de potência Rx com retenção • 15/12/2026

Implementado e em produção. READ_ONLY=true. Nenhuma escrita na OLT, MikroTik, VPN, clientes ou GPON. Volumes preservados. A sessão foi interrompida por queda de conexão e retomada sem refazer etapas. Política, semântica e tamanhos em RETENCAO.md.

**Decisões.** Camadas em tabelas próprias (migração 003, só cria tabelas). Instantes UTC. Chave (olt, serial, instante) evita duplicar o ciclo. Bruto só sai depois de consolidado. Falta de leitura aparece como linha cortada. LOS, DyingGasp e offline vêm dos estados. Manutenção horária no agendador, sem OLT. Autovacuum mais cedo nas três tabelas de maior giro.

**Migração em produção.** Backup verificado antes. Depois: history 537, alarms 56, onus 279 e audit 39, todos os identificadores anteriores presentes, contas 2, OLT 1. Backfill importou o histórico existente sem remover nada. Uma hora depois a manutenção horária tinha rodado sozinha, sem erro no log e sem amostra duplicada.

**Evidências.**
- PostgreSQL isolado (contêiner descartável, só loopback, já removido): 31 testes OK, inclusive integração antes pendente da Fase 14.
- Recuperação: pg_dump e pg_restore da base simulada (513 mil linhas horárias) com checksums idênticos nas 5 tabelas, e a manutenção continuou na base restaurada.
- `scripts/restore-drill` do backup real: 279 ONUs, 3 migrações, histórico Rx presente, sem sessões ou reservas.
- Escala: 235 ONUs por 372 dias estabiliza em 150 MB de banco (projeção ≈170 MB com 279). Manutenção ≈0,9 s, consulta por ONU 40 a 100 ms. A primeira tentativa falhou por falta de espaço no tmpfs do contêiner de teste, não no código.
- Telas: browser.cjs (18 telas) e browser_real.cjs com cópia temporária do inventário real (destruída), incluindo os 5 períodos, sem erro de console. Gráfico conferido em imagem nos dois temas. Corrigidos o plural "interrupções" e a contagem de lacuna já explicada por LOS.

**Pendências.** Crescimento real por dia e mês: `python -m premium storage` mostra a partir do segundo dia de registros. Conferir após 7 dias (primeira limpeza do bruto). Conferir os 14 nomes repetidos (Fase 14) e a média dos ciclos após 24 h.

**Retomada.**
```sh
cd /root/premium-olt-manager && docker compose ps && docker compose exec -T panel python -m premium storage && python3 -m unittest discover -v && node tests/frontend.test.mjs
```

## Fase 16 • Conferência após nova queda de conexão • 15/12/2026

A Fase 15 estava concluída e salva (`309cdf9`). Nada foi refeito nem reimplantado. READ_ONLY=true, volumes preservados, nenhuma escrita na OLT, MikroTik ou VPN.

**Estado.** db, panel e backup healthy. OLT online, sem erro. Ciclos de estado (43 comandos, ~27 s) e ópticos (95 a 96 comandos, ~115 s) com sucesso. Manutenção horária rodou às 22:10 e 23:10 UTC.

**Integridade.** Backup `backup-20261215T221041972441Z` verificado (o restore-drill dele já havia passado na Fase 15). Comparação registro a registro com o banco atual: history, audit, onus, accounts, rx_samples, rx_hourly e rx_events sem nenhum registro faltando. Sem amostra duplicada ou órfã, horas fechadas iguais ao bruto (n, mín., máx., média). `premium validate`: 279/279, aprovado.

**Testes.** 113 Python (15 de PostgreSQL ignorados, aprovados na Fase 15 e sem mudança no código Python desde então), 12 do frontend, browser.cjs (18 telas) e browser_real.cjs com cópia temporária destruída depois.

**Correção no teste.** browser_real.cjs falhou uma vez (26 críticos contra 25). Causa no servidor de teste: reimportar o snapshot fazia o detalhe óptico antigo (-27,21 dBm) sobrepor o Rx em lote mais novo (-26,99 dBm). `tests/serve_real_copy.py` passou a copiar as amostras sem reinterpretar. O painel em produção estava correto. Nenhuma mudança no produto.

**Pendências.** Crescimento por dia e mês (`premium storage`, a partir do segundo dia de registros). Primeira consolidação diária após a virada do dia UTC. Primeira limpeza do bruto em 7 dias. Conferir os 14 nomes repetidos.

**Retomada.** O mesmo comando da Fase 15.

## Fase 17 • Autorização segura de ONUs novas • 16/12/2026

Implementada e publicada no painel local. READ_ONLY=true. Nenhuma escrita na OLT, nenhuma ONU autorizada, alterada ou reiniciada; VLANs, perfis, portas, MikroTik e VPN intocados. Fluxo, executor, proposta e condições em PROVISIONAMENTO.md.

**Aproveitado.** Templates veip-v1, flow-v1 e flow-1ge-v1, validação de plans.py e reserva local. **Novo.** provisioning.py, zte/writer.py, simulador com escrita e falhas, migração 004, rotas, tela provision.js.

**Decisões.** Canal de escrita inexistente para equipamento real, em vez de um botão desligado. Cadastro e serviço em sessões separadas com conferência entre elas. Sem write e sem rollback automático. Nenhum tráfego automático novo na OLT.

**Evidências.**
- Python: 155 testes, OK (32 de PostgreSQL ignorados na execução comum).
- PostgreSQL isolado: 73 de 73 (integração, retenção e autorização, incluindo disputa paralela).
- Frontend 13 de 13. browser.cjs: 18 telas e autorização completa (8 execuções seguidas sem falha após corrigir uma corrida no próprio teste). browser_real.cjs com cópia temporária destruída depois.
- Migração 004 ensaiada em cópia do banco de produção em contêiner descartável: 17 tabelas idênticas, fora schema_changes; 3 novas.
- Produção após publicar: 279 ONUs, ciclo óptico de 00:28 UTC ok (96 comandos, 118 s), sem erro no log. Executor de leitura recusou 19 de 19 comandos de escrita; rotas sem sessão recusadas. MCP: 16 ferramentas de leitor, somente leitura.
- Skills: as 14 de skills-local lidas e aplicadas como critério.

**Não exercitado em campo.** "Buscar agora" e a conferência da confirmação contra a OLT real; resposta `uncfg` com ONU pendente; prompts do modo de configuração.

**Pendências.** As condições de PROVISIONAMENTO.md. Conferir os 14 nomes repetidos. Crescimento diário do histórico.

**Retomada.**
```sh
cd /root/premium-olt-manager && docker compose ps && python3 -m unittest discover -v && node tests/frontend.test.mjs && node tests/browser.cjs
```

## Fase 18 • Validação operacional da descoberta na AMARO • 16/12/2026

READ_ONLY=true. Único comando novo enviado à OLT: `show gpon onu uncfg` (leitura). Nenhuma ONU autorizada; clientes, OLT, MikroTik e VPN intocados.

**Correção antes do teste.** A exclusão de sessões valia só dentro do processo do painel. Adicionada trava por equipamento entre processos (premium/zte/driver.py), publicada no painel.

**Método.** Mesmo manipulador de API, serviço e driver do painel, executados no container com banco em memória copiado do real e contas efêmeras. O botão não foi clicado com a conta real (a senha é só do administrador). O clique na tela foi testado no laboratório (browser.cjs).

**Resultados em campo (UTC).**
- 00:40:35 busca: HTTP 200 em 3,66 s (inclui conexão e login). OLT: `%Code 62310-GPONSRV`. OLT 0, painel 0. Estado vazio renderizado.
- Repetição imediata: 409, nenhum comando. Leitor e sem CSRF: 403, nenhum comando.
- 00:43:27 busca durante a coleta: esperou 16,4 s (espera e conexão), comando às 00:43:43,9, depois do fim da coleta. Total 19,9 s. Coleta ok, 43 comandos, 279 ONUs.
- Amostragem de processos a cada 0,3 s por 7 min (1043 amostras): máximo de 1 sessão SSH; 4 sessões sem sobreposição.
- Templates com catálogo real: veip-v1 19, flow-v1 28, flow-1ge-v1 25 comandos, todos recusados pelo terminal real; sem write.
- Confirmação: operador 403; senha e serial errados 409 sem tocar na OLT; correta com serial sintético leu a OLT e recusou ("não aparece mais"), estado rejected, auditada. Execução em modo de produção: 409 READ_ONLY, sem comandos, evento "bloqueada". Senhas ausentes da auditoria.
- Produção depois: 279 ONUs, provision_ops 0, reservas 0, sem erro no log.

**Não validado.** Resposta `uncfg` com ONU pendente (serial, slot e porta só conferidos em laboratório e com lista vazia em campo), leitura das 16 portas na confirmação e prompts do modo de configuração.

**Testes locais.** 157 Python (32 de PostgreSQL ignorados; os 73 de PostgreSQL da Fase 17 não foram repetidos porque o banco não mudou), 13 frontend, browser.cjs.

**Retomada.** Quando houver ONU pendente, o administrador clica "Buscar agora" e a sessão seguinte compara serial, slot e porta. `cd /root/premium-olt-manager && docker compose ps && python3 -m unittest discover -v`

## Fase 19 • Preparação (aguardando aprovação) • 16/12/2026

Nenhuma ONU desautorizada ou alterada. READ_ONLY=true. Uma sessão de leitura na AMARO (34 comandos `show`, 43 s) para o backup.

**Candidatas (HGU-MITRA/ASKY, veip-v1, VLAN 10, 1G/1G, working).** MSTC0000A001 1/8/16:7; TLCM0000A008 1/8/1:27; MSTC0000A004 1/8/16:5; TLCM0000A006 1/8/1:17; TLCM0000A007 1/8/2:37. Sugerida primeiro: MSTC0000A001, se o administrador confirmar que pode ficar fora do ar. Nenhuma ONU de teste identificada.

**Backup.** backups/fase19/ (0700, arquivos 0600, fora do git): leitura bruta, um roteiro por ONU e SHA256SUMS. Configuração na OLT igual ao veip-v1, sem linhas extras nem referências externas.

**Não garantido.** Ajustes internos da ONU (PPPoE, Wi-Fi), registros do SmartOLT, aceitação dos comandos pela C300 (nunca executados).

**Pendente do administrador.** Escolher ONU e janela; confirmar acesso local, PPPoE e Wi-Fi anotados, situação no SmartOLT, backup da configuração da OLT; decidir quem executa (o painel não tem escrita nem desautorização).

## Fase 20 • Reprovisionamento individual em simulação • 16/12/2026

Publicado no painel. READ_ONLY=true. Nenhuma desautorização ou autorização real; nenhum comando novo enviado à OLT. Fluxo em PROVISIONAMENTO.md.

**Feito.** replacement.py, zte/replacer.py, migração 005, tela maintenance.js, comando `release`, simulador com remoção.

**Decisões.** Backup só de configuração idêntica a um template; liberação criada apenas no servidor, uso único e um equipamento; retomada nunca repete `no onu`; um reprovisionamento em aberto por OLT.

**Evidências.**
- 182 testes Python (43 de PostgreSQL ignorados na execução comum); 98 de 98 no PostgreSQL isolado; frontend 14 de 14; browser.cjs com o ciclo completo e liberação.
- Ensaio com as respostas reais da copa.1 (leitura da Fase 19) em memória: restauração igual ao roteiro manual, 24 comandos, 96 falhas injetadas e recuperadas, quatro vizinhas intactas.
- Migração 005 em cópia do banco real: dados idênticos, 3 tabelas novas.
- Produção: 279 ONUs, maint_ops 0, sem canal de escrita, 18 de 18 comandos recusados pelo terminal real.

**Não validado.** "Gerar backup e prévia" pelo painel contra a OLT real (o running-config global completo não passou pelo novo código), comportamento da C300 em modo de configuração, ONU recém-cadastrada e sem serviço, SmartOLT.

**Retomada.** `cd /root/premium-olt-manager && docker compose ps && python3 -m unittest discover -v && node tests/frontend.test.mjs && node tests/browser.cjs`

## Correção • "Falha de comunicação" no backup individual • 16/12/2026

**Sintoma.** "Gerar backup e prévia" da copa.1 mostrava falha de comunicação.

**Causa raiz.** O painel desistia de qualquer requisição em 20 s (frontend). O backup lê a OLT dentro da requisição e leva ~34 s (21 s só no `show running-config`). O servidor concluía normalmente. Sem erro no log, sem relação com concorrência ou com o túnel.

**Solicitação anterior.** Criou a prévia às 01:53:16 UTC, só com leitura, sem liberação e sem execução; expira em 10 minutos.

**Correção.** Prazo de 360 s para as seis rotas que leem a OLT (backup, confirmação, conferência, autorização e busca), texto de espera, lista recarregada quando a requisição falha e duração da leitura na auditoria. Não houve mudança no executor nem nos comandos.

**Verificação.** Navegador contra a AMARO real, em instância temporária (mesmo código, banco em memória, conta descartável): antes, erro aos 20,1 s com o servidor terminando aos 34,2 s; depois, prévia na tela aos 34,3 s e cancelada. Somente `show`. Laboratório: browser.cjs atrasa a resposta em 22 s. 182 Python, 15 frontend.

**Limite conhecido.** A leitura continua síncrona; se a conexão cair, reabrir a lista mostra o resultado. A confirmação repete a leitura (~34 s).

## Leitura assíncrona do reprovisionamento • 16/12/2026

**Relato.** O erro continuava em produção após a correção anterior.

**Evidências.** Os arquivos servidos pelo contêiner eram idênticos aos do repositório, com no-store. A auditoria mostra login às 02:27:34 UTC e prévia criada com sucesso às 02:28:42. A prévia "22:53:16 (Brasília), Expirada" é a antiga, de 01:53:16 UTC.

**Causa provável (não comprovada; não há log de acesso).** Aba aberta antes da publicação: novo login não recarrega o JavaScript, que mantinha o limite de 20 s e não atualizava a lista após a falha.

**Correção.** Backup, confirmação e conferência viram tarefa em memória (premium/jobs.py) consultada a cada segundo; pedido igual reaproveita a tarefa ou a prévia existente; espera a coleta automática em vez de recusar; senha conferida antes. Versão do frontend em X-Panel-Build. Rotas antigas respondem 409 pedindo recarga e gravam panel.outdated_client. "Autorizar" e "Buscar agora" continuam síncronos com prazo de 360 s. Reiniciar o painel descarta a tarefa (só leitura).

**Validação.** Contêiner de produção: arquivos idênticos, 401 sem sessão, READ_ONLY true. Navegador contra a AMARO real em instância temporária no mesmo contêiner: resposta inicial em 0,0 s, progresso de 0 a 21, página recarregada no meio com progresso retomado, prévia aos 34,7 s, pedido repetido sem nova leitura, aba antiga orientada, recarga automática no login, prévia cancelada, zero erros. 186 testes Python (43 PostgreSQL ignorados), 6 da tarefa e do fluxo no PostgreSQL isolado, 16 frontend, browser.cjs com leitura de 23 s.

**Pendente.** O clique do administrador no painel de produção com a conta real (a senha é só dele). Conferir depois na auditoria: maintenance.read_started seguido de maintenance.preview.

## Validação do administrador em produção • 16/12/2026 09:45 (Brasília)

Geração de backup e prévia da copa.1 (MSTC0000A001, 1/8/16, ID 7) pelo painel, com a conta real, validada pelo administrador: barra de progresso funcionou. Auditoria (UTC): maintenance.read_started 12:45:21, maintenance.preview 12:45:56, evento "9 linhas, template veip-v1, leitura em 35 s", cancelamento 12:47:54. Encerra a pendência "clique com a conta real".

## Fase 21 • Canal de escrita controlada • 16/12/2026

Implementado, testado só em simulação e publicado **fechado**. READ_ONLY=true. Nenhuma ONU desautorizada ou autorizada; nenhum comando de configuração enviado à OLT.

**Feito.** zte/channel.py, release.py, migração 006, liberação também na autorização, backup da porta, padrões de ONU nova, espera pela ONU, execução em segundo plano.

**Trava.** O canal exige READ_ONLY=false; a aplicação não inicia assim. Habilitar pede mudança explícita em settings.py, em fase própria.

**Evidências.** 207 testes Python (47 PostgreSQL ignorados); 106 de 106 no PostgreSQL isolado; 16 frontend; browser.cjs com liberação nos dois fluxos; 17 testes do canal contra CLI de mentira em PTY. Migração 006 em cópia do banco real: dados idênticos, 1 tabela nova. Produção: arquivos iguais ao repositório, canal recusa abrir, 279 ONUs, write_release 0.

**Não comprovado na C300.** Modo de configuração, `no onu`, padrões de ONU nova, OMCI de ONU sem serviço, tempo de retorno, SmartOLT.

**Próximo passo, com autorização específica.** Capturar respostas reais em sessão acompanhada e ensaiar em ONU de teste própria; decidir sobre READ_ONLY e `write`; revisar o texto do CLAUDE.md sobre o executor.

## Fase 22 • Revisão operacional antes do primeiro teste real • 16/12/2026

READ_ONLY=true. Na OLT, somente leituras. Nenhuma escrita, desautorização ou reinicialização.

**Publicação conferida.** Fase 21 no painel (arquivos iguais ao repositório), migração 006 aplicada, db, panel e backup healthy, write_release 0.

**Achado corrigido.** O driver apagava a indentação da linha seguinte a cada `--More--`. No `show running-config` (224 páginas) blocos ficavam partidos: a leitura estruturada via 67 dos 279 cadastros. Afetava a conferência de referências externas e serial duplicado do backup; as leituras curtas por ONU não paginam neste caso e o backup da copa.1 não mudou. Depois da correção: 279 de 279.

**Outros ajustes.** Trava de alvo único, eventos de liberação, resposta inesperada registrada, `premium fingerprint`.

**copa.1.** Backup refeito às 14:09 UTC (9 linhas, veip-v1, working), igual ao roteiro manual. Cópias em backups/fase22/ (fora do git). Backup do banco 20261216T134901.

**Evidências.** 212 testes Python (47 PostgreSQL ignorados); 106 de 106 no PostgreSQL isolado, executado antes das correções do driver e da impressão digital, que não tocam o banco. Duas comparações seguidas da impressão digital na OLT real: nenhuma diferença.

**Não verificado.** SmartOLT e ReceitaNet (sem acesso; o projeto não tem integração com nenhum). C300 em modo de configuração. Nenhum ensaio de recuperação em equipamento real.

**Pendente do administrador.** Condições do ROTEIRO-TESTE-COPA1.md; autorizar a fase de habilitação.

**Retomada.** `cd /root/premium-olt-manager && python3 -m unittest discover -v`; ler ROTEIRO-TESTE-COPA1.md.

## Fase 22, continuação • descoberta e prova de preservação pelo painel • 16/12/2026

**Informado pelo administrador.** copa.1 (MSTC0000A001, 1/8/16, ID 7) reservada para os testes reais, pode ficar fora do ar. Não é autorização de execução. READ_ONLY=true.

**Feito.** A execução do reprovisionamento ganhou: espera da ONU como pendente na própria porta antes de recadastrar; impressão digital antes e depois, com o resultado na tela e na conferência por leitura; botão com nome real fora do laboratório. Alterações em linhas de porta que não são cadastro agora contam como fora do alvo. Simulador corrigido: punha cadastros depois do "!".

**Evidências.** 215 testes Python (47 PostgreSQL ignorados); 106 de 106 no PostgreSQL isolado; 16 frontend; browser.cjs. Produção publicada; na OLT só leituras; impressão digital de referência refeita (279 cadastros, 575 blocos) e estável; backup da copa.1 às 16:02 UTC, 9 linhas, 24 comandos.

**Não comprovado.** Formato real de ONU pendente em `show gpon onu uncfg`; modo de configuração; SmartOLT e ReceitaNet.

**Falta.** Administrador revisar ROTEIRO-TESTE-COPA1.md e autorizar a habilitação e a execução.

## Fase 23 • Habilitação controlada preparada, NÃO ativada • 16/12/2026

**Autorizado pelo administrador:** aprovar o roteiro da Fase 22 e preparar a habilitação só para copa.1. **Não autorizado ainda:** ativar a escrita ou executar o teste. Produção em READ_ONLY=true; nenhuma escrita; na OLT, somente coletas normais.

**Feito.** writegate.py (alvo fixo e janela), settings.py, compose.yaml (só o panel), contexto de comandos no canal, liberação recusada a outros equipamentos, auditoria da janela, `premium write-status`, avisos corretos na tela, comandos de ativar/desativar no roteiro.

**Evidências.** 221 testes Python (47 PostgreSQL ignorados); 106 de 106 no PostgreSQL isolado; 16 frontend; browser.cjs. Container sem rede com o inventário real: 278 de 278 recusadas em permissão, abertura de canal, ambiente e comandos; alvo aceito. Subida ensaiada isolada: alvo exato sobe habilitado; outro alvo ou sem prazo não sobe; prazo vencido sobe somente leitura. `docker compose config` conferido com e sem as variáveis. Produção publicada: write-status 0 de 279.

**Não testado.** Os comandos de ativação na implantação real (não executados de propósito). C300 em modo de configuração.

**Retomada.** ROTEIRO-TESTE-COPA1.md; aguardar aprovação de data e hora da execução.

## Fase 24 • Preparação operacional • 16/12/2026 17:39 UTC

READ_ONLY=true. Escrita não ativada; nenhuma desautorização. Aguarda confirmação final do administrador.

**Correção antes do teste.** O fluxo aceitava só resposta vazia ou [Successful]; a CLI ZTE costuma imprimir um aviso em `configure terminal`, o que pararia o teste no primeiro comando. Aceito exatamente esse aviso, só nesse comando. Formato ainda não observado nesta OLT.

**Verificado.** 223 testes Python (47 PostgreSQL ignorados; a mudança não toca o banco). Publicado e healthy. Backup do banco 20261216T173926. copa.1: 9 linhas, veip-v1, working, Rx -17,47 dBm; 24 comandos iguais ao roteiro; restauração igual ao manual. Configuração igual à referência da Fase 22 (alvo e restante; 279 cadastros). Estados ao vivo: 230 working, 30 DyingGasp, 19 LOS (anteriores ao teste). Porta 1/8/16: ID 2 DyingGasp; 4 a 7 working. Sem ONU pendente, operação aberta, liberação ou variável de escrita. Evidências em backups/fase24/.

**Só o administrador verifica.** Acesso manual à OLT, cópia da configuração do dia, roteiro fora do servidor, SmartOLT, ReceitaNet, ONU acessível, ninguém operando.

## Primeiro teste real e correção • 16/12/2026

**Teste (operação b2e7ad55e0614c7c91db4f4190b61884, 18:02 a 18:09 UTC).** Executado pelo administrador. Backup, confirmação, liberação, impressão digital (279) e conferência prévia passaram. No comando 1 (`configure terminal`) a C300 respondeu prompt `ZXAN(config)#` e `%Info 20272: Enter configuration commands, one per line. End with CTRL/Z.`. O fluxo interrompeu. Estado `failed`. Somente esse comando foi enviado; a ONU não foi desautorizada.

**Causa.** O aviso aceito na Fase 24 foi escrito de memória (`CNTL/Z`, sem `%Info 20272:`) e não correspondia ao real. Erro de implementação, não da OLT. Prompt, modo privilegiado, remoção do eco, CR/LF e leitura SSH funcionaram.

**Depois do teste (leitura 18:12 UTC).** copa.1 working, -17,50 dBm, registro, interface e OMCI iguais ao backup. Contra a impressão digital da própria operação: 278 preservadas, nada alterado. Estados: 230 working, 30 DyingGasp, 19 LOS; sem pendentes. Evidências em backups/fase25/.

**Correção.** Aceito exatamente o texto observado, só em `configure terminal`. Simulador e CLI de mentira respondem como a C300; com o padrão antigo a suíte reproduz a falha. 224 testes Python (47 PostgreSQL ignorados; PostgreSQL não repetido, a mudança não toca o banco). Publicado em READ_ONLY=true. Nenhuma nova execução.

**Risco restante.** Respostas dos comandos 2 a 24 nunca foram observadas. Uma mensagem inesperada depois de `no onu` deixaria a copa.1 removida, e a retomada passaria pelos mesmos comandos. Recomendado antes de repetir: percurso manual sem alteração (ROTEIRO-TESTE-COPA1.md) e acesso manual pronto.

## Prompts reais da C300 e preparação da segunda tentativa • 16/12/2026

**Informado pelo administrador.** Transcrição manual dos contextos (COMANDOS-ZTE.md). Revelou que o prompt OMCI é `ZXAN(gpon-onu-mng 1/8/16:7)#`; o código esperava `ZXAN(gpon-onu-mng)#` e o leitor do canal nem delimitaria a resposta. A segunda tentativa teria parado depois do `no onu`, com a copa.1 removida.

**Correção.** Prompt esperado calculado com porta e ID da ONU liberada; o canal se fecha em qualquer prompt diferente; o delimitador aceita o formato real, a aceitação continua exata. Simulador fiel. Restrição à copa.1 inalterada. READ_ONLY=true.

**Evidências.** 229 testes Python (47 PostgreSQL ignorados; a mudança não toca o banco). Transcrição lida inteira e fragmentada; 9 prompts errados em cada um dos 8 passos interrompem; com o código anterior o fluxo simulado termina `uncertain`. Publicado; write-status 0 de 279. Nenhuma escrita na OLT por esta fase.

**Leitura 18:41 UTC.** Backup do banco 20261216T184147. copa.1 working -17,47 dBm, igual ao backup; 24 comandos iguais; configuração igual à da Fase 24; 279 cadastros; sem pendentes nem operações. Estados: 229 working, 31 DyingGasp, 19 LOS. A diferença é 1/8/3:30 (working → DyingGasp), sem mudança de configuração. backups/fase26/.

**Ainda não observado.** Respostas de `no onu`, cadastro, linhas de serviço e linha de ONU pendente.

**Próximo.** Decisão do administrador: tentar pelo painel com acesso manual pronto, ou antes capturar as respostas restantes à mão. Sem execução automática.

## Teste manual real concluído e preparação do teste definitivo • 16/12/2026

**Informado pelo administrador.** Desautorização, descoberta e reautorização manuais da copa.1 concluídas. `no onu 7` e cadastro: `.[Successful]`; uncfg vazio: `%Code 62310…`; pendência `gpon-onu_1/8/16:1 MSTC0000A001 unknown`; demais linhas sem mensagem; syncMib/OMCC disable/potência N/A antes de working; no `exit` de `ZXAN#`: `The configuration is changed,confirm to logout without saving? [yes/no]:`, respondido `yes`. Final: working, ONU -17,472 dBm, OLT -19,066 dBm. **Navegação pela copa.1 ainda não confirmada.**

**Feito.** `.[Successful]` aceito só em `no onu` e cadastro (um ou mais pontos); demais linhas só resposta vazia. Encerramento com `exit` e `yes` apenas à pergunta exata, somente sem falha e fora da configuração; resultado registrado. Espera por working e Rx antes da conferência final, com repetição da leitura; descoberta e sincronização até 5 min cada. Índice da pendência não é usado como ID. Simulador e CLI de mentira reproduzem o teste.

**Evidências.** 242 testes Python (47 PostgreSQL ignorados; sem mudança de banco); 16 frontend. Publicado em READ_ONLY=true; write-status 0 de 279. Leitura 19:18 UTC: copa.1 igual ao backup (9 linhas), working -17,448 dBm; contra a leitura anterior ao teste manual, 278 preservadas e nenhuma mudança de estado. Backup do banco 20261216T191851; backups/fase27/.

**Atenção.** A configuração global da OLT tem alterações não salvas; não executar write.

**Próximo.** Administrador ativa a escrita e executa pelo painel (ROTEIRO-TESTE-COPA1.md).

## Teste pelo painel: parada no comando 22 • 16/12/2026

**Operação d26ec6a359834479adf9731af547d2f3 (19:28 UTC).** Desautorização, descoberta, cadastro e comandos 1 a 21 confirmados. Comando 22 (`switchport-bind switch_0/1 veip 1`): `%Code 63865-GPONRM : Execute error in NP.` Sessão fechada, estado `partial`.

**Leitura 19:30 UTC.** copa.1 working, OMCC enable, Rx -17,448 dBm, cadastrada no ID 7; interface completa; OMCI com `service internet`, **falta só o switchport-bind**. 278 preservadas. backups/fase28/.

**Causa (hipótese, não provada).** As linhas de serviço foram enviadas 13 s após o cadastro, antes da sincronização OMCI. No teste manual não houve erro. A linha não estava aplicada.

**Correção.** Antes das linhas de serviço o fluxo espera working com OMCC enable (até 5 min); sem isso não envia e fica `partial`. O erro continua interrompendo. 244 testes Python (47 PostgreSQL ignorados; sem mudança de banco).

**Implantação.** Imagem construída, painel NÃO reiniciado porque a operação estava aberta. Entra em vigor na próxima recriação do panel (o comando de desativar a escrita já faz isso).

**Recuperação.** Pelo painel (confirmar retomada, liberar, executar): envia 5 comandos, sem desautorizar. Manual: configure terminal; pon-onu-mng gpon-onu_1/8/16:7; switchport-bind switch_0/1 veip 1; exit; end. Sem write.

## Publicação no GitHub (18/12/2026)

- Preparada para o repositório privado `passos841-bit/premium-olt-manager`, versão 1.0.0. Nada foi enviado ainda.
- Auditoria (Gitleaks 8.30.1 + verificações próprias, `scripts/auditar-publicacao`): sem credenciais, chaves ou tokens no histórico. Havia IPs públicos/VPN e serials reais de ONU em docs, testes e versões antigas do código: a cópia publicável foi sanitizada (valores fictícios), a história original continua em `.local-history` e em cópia de segurança.
- Resolvido (18/12/2026): host de gerenciamento, porta, usuário SSH e impressão digital da OLT saíram do código e dos scripts: ficam em `config/olt-amaro.json` (ignorado pelo Git), em `PREMIUM_OLT_CONFIG` ou no vínculo do volume de segredos (`premium/site.py`). A validação da chave do equipamento não mudou. A produção só passa a usar o código novo quando a imagem for reconstruída; a configuração já existe no volume.
- Pendente: reescrever o histórico publicado (valores antigos ainda estão nos commits do GitHub). Candidato em /root/premium-olt-manager-publish-v2, aguardando aprovação.
- Retomada: ver docs/PUBLICACAO.md; correspondência dos checkpoints em docs/CHECKPOINTS.md (cópia publicável).

## Estado final (18/12/2026)

- Imagem `premium-olt-manager:0.1.0` reconstruída com a identidade da OLT em configuração local; painel e backup recriados com ela (banco e volumes intactos, escrita só na `amaro`). Health 200 pelo domínio; rotas protegidas exigem autenticação.
- GitHub (privado, `passos841-bit/premium-olt-manager`): histórico sanitizado publicado, `main` e tag `v1.0.0`, auditoria LIMPA no remoto. Deploy key v2 (`~/.ssh/premium_olt_github_v2`).
- Dois repositórios: `/root/premium-olt-manager` (produção; história original em `.local-history`, `scripts/git-local`) e `/root/premium-olt-manager-publish-v2` (cópia sanitizada que vai ao GitHub). Mudanças novas entram nos dois; a publicada passa por `scripts/auditar-publicacao`.
- Pendências: remover a deploy key v1 no GitHub (se ainda listada); alterar velocidade ainda não testada na OLT real; guardar `config/olt-amaro.json` e `/root/premium-git-backups` fora da VPS.
- Retomada: `scripts/git-local log --oneline`; `docker compose ps`; testes com `python3 -m unittest discover -v`.
