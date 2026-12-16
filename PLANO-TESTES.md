# Verificação e aceite

Todos os testes normais usam bases descartáveis e equipamento simulado. Não apontar as suítes para a AMARO, banco de produção ou credenciais reais.

## Regressão local

```sh
python3 -m unittest discover -v
node tests/frontend.test.mjs
python3 -m compileall -q premium tests
node --experimental-strip-types --check frontend/types.d.ts
scripts/git-local diff --check
```

O último comando do Node verifica sintaxe das declarações. Não substitui a verificação de tipos pelo tsc. Neste ambiente o executável Node 22 permite executar o arquivo de testes diretamente, sem subprocesso do executor de testes.

| Camada | Critério de validação |
|---|---|
| SSH e CLI | Terminal simulado com login e enable, prompt dividido, paginação, desconexão, modo incorreto, pin errado, limites de fila e proibição das mutações |
| Parsers | Duas HGUs históricas, potências em dBm e perdas em dB, estado, 62310, baixa completude, SN, perfis e separação de VLANs |
| Persistência | Migrações repetíveis e conferidas, rollback, lote incompleto, retenção, troca de posição, falhas de banco e conflitos concorrentes |
| Autenticação | Sessão aleatória, expiração, revogação, último administrador, tentativas por conta e IP, CSRF, origem e RBAC |
| Provisionamento | Três templates, falha após cada confirmação simulada, proteção de seriais e posições, reconstrução do plano e ausência de transporte de escrita |
| Interface | 18 páginas, modo sem coleta, filtros compostos, várias VLANs, CSV seguro, paginação, gráficos, exclusão de registros retidos e integração do plano |
| MCP | Negociação pelo stdio, processo real com base temporária, lista por papel, 16 ferramentas do operador e recusa de parâmetros extras |
| Backup | SHA-256, integridade SQLite, rotação preservando cópias válidas, recusa de destino existente, restauração e sessões removidas |
| Implantação | Leitura estática de Compose, vínculos de dispositivo, geração e validação TLS e intenção de atribuição de UID por mock |

## Dependências e testes pendentes

Em máquina com rede e permissão para instalar no projeto, preparar ambiente virtual Python compatível e instalar `python3 -m pip install -r requirements-dev.txt`. As dependências diretas estão fixadas. A resolução transitiva, as imagens e seus digests precisam ser registrados após a primeira construção validada. Não houve geração de lock completo nesta sessão.

Para PostgreSQL criar banco descartável isolado chamado premium_test. Fornecer a senha por PGPASSFILE 0600 em diretório privado. O teste verifica o nome do banco, cria um schema aleatório, testa migração, autenticação, importação e disputa de ID, e remove o schema que criou. A URL não precisa conter credenciais secretas.

```sh
PREMIUM_TEST_POSTGRES_URL=postgresql://testador@127.0.0.1/premium_test python3 -m unittest tests.test_db_pg -v
```

Para o Playwright, no ambiente virtual e em uma estação de teste com Chrome Headless Shell e permissão para loopback, executar na raiz do projeto os comandos abaixo.

```sh
npm install --ignore-scripts
npx playwright install chromium --only-shell
npm run test:browser
```

O processo Python abre FastAPI real por HTTPS em porta aleatória de 127.0.0.1, com base em memória. Só aceita o simulador. O teste usa credencial efêmera pelo pipe, confia no certificado efêmero somente nesse contexto, testa login, menu, tema, ações, busca, CSV, detalhes, cadastro protegido, simulação, resolução móvel e logout. Inspecionar artifacts/login.png, dashboard.png e mobile.png para legibilidade, foco, sobreposição, contraste e rolagem. Não há screenshots válidos nesta sessão.

## Verificação de campo

Depois da autorização de infraestrutura e do vínculo seguro, observar o primeiro ciclo e o primeiro rodízio completo. Comparar saídas sanitizadas dos comandos permitidos com os resultados do backend e de `python -m premium compare`. Validar em separado contagem de cadastros e pendências, VLANs configuradas e utilizadas, perfis reais, sinal, LOS, DyingGasp e timestamps. Mudança em relação a 279 ONUs exige reconciliação, nunca criação ou exclusão. As duas HGUs de referência já existem. Testar recuperação de serviço e restauração em ambiente isolado. Comprovar que a VPS não publica banco, painel de administração ou MCP e que SSH, WireGuard, PM2 e SmartOLT permanecem íntegros.

## Autorização de ONUs (Fase 17)

`tests/test_provisioning.py`: três templates, GPON fora de operação, ID ocupado, serial duplicado em outra porta, pendência que sumiu, desconexão e timeout em cada comando, erro e prompt inesperado em cada comando, cadastro silenciosamente não aplicado, configuração preexistente no ID, reconciliação e resolução, concorrência, confirmação e expiração, avisos, auditoria sem segredos, injeção em cada campo, gerador adulterado, ausência de canal real, bloqueio em serviço de produção, READ_ONLY=false, busca avulsa, papéis e limite de senha. A classe `Postgres` repete o fluxo no banco isolado e disputa seis prévias em paralelo. `tests/browser.cjs` percorre a autorização completa no navegador, inclusive senha errada e tela móvel.

```sh
PREMIUM_TEST_POSTGRES_URL=... python3 -m unittest tests.test_db_pg tests.test_retention tests.test_provisioning
```

## Validação operacional (Fase 18)

`tests.test_zte_driver.CrossProcessLock` prova a espera e a desistência com um segundo processo. Em campo: clicar "Buscar agora" com um administrador, comparar com `show gpon onu uncfg`, e repetir quando houver uma ONU pendente.

## Reprovisionamento (Fase 20)

`tests/test_replacement.py`: três templates, ida e volta idêntica, configuração fora do template, referência externa, serial e ID divergentes, um equipamento por vez, liberação única e expirada, mudança depois da confirmação, desconexão, timeout, erro e prompt em cada comando com retomada, comando ignorado em silêncio, mudança em ONU vizinha, ID ocupado, reinício, produção sem escrita, papéis e ausência de rota de liberação. `tests/browser.cjs` faz o ciclo no navegador, incluindo a liberação.

## Canal de escrita (Fase 21)

`tests/test_channel.py`: travas de READ_ONLY, ciclo completo e autorização pelo canal real contra `tests/fake_c300.py`, ausência de liberação, desconexão, timeout, erro, prompt e comando ignorado, retomada em nova sessão, padrões tolerados e padrões com serviço, ONU que não volta, backup que falha, lista fechada e canal morto após falha.

## Fase 22

Alvo do servidor (outro equipamento recusado), READ_ONLY=false sozinho não abre, resposta inesperada guardada, impressão digital (mudança no alvo × fora dele, quebra de linha, carimbo de hora), paginador com indentação preservada.

Descoberta ausente ou em outra porta interrompe e a retomada restaura; mudança fora do alvo mantém a operação aberta.

## Fase 23

Alvo real fixo, ambiente não troca o alvo, prazo obrigatório/limitado/vencido, contexto de comandos, 278 outros recusados, liberação recusada a outros, limpeza na subida.

Resposta real a `configure terminal` reproduzida no simulador; variações e outros comandos continuam recusados.

Transcrição real da C300 (inteira e fragmentada), todas as transições e prompts errados em cada passo.
