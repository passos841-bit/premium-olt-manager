# Histórico

Versionamento semântico (ver docs/PUBLICACAO.md). A primeira versão oficial é a **1.0.0**. As entradas
0.x são pré-lançamentos; as 0.9.0 a 0.9.6 foram numeradas 1.0.0 a 1.6.0 nas notas internas de 16/12/2026
e foram renumeradas para não colidir com a versão oficial.

## 0.1.0 • 15/12/2026 • laboratório

- Preparação local, referências históricas e 14 skills técnicas com validação de estrutura.
- Camada de serviço, API FastAPI, sessões, papéis, auditoria, migrações SQL e adaptadores SQLite e PostgreSQL.
- Driver C300 de leitura, fila por equipamento, integração com simulador e coleta de detalhes por rodízio.
- Painel com 18 telas, temas, pesquisa, exportação, gráficos e prévia de autorização.
- Três templates versionados, validação dos blocos e reserva local temporária.
- MCP por stdio, 16 ferramentas de operador, testes de interface e cópias verificáveis.
- Correções de consistência da auditoria, classificação de falhas, proteção das cópias válidas e remoção de duplicatas dos totais após reconciliação.
- Docker Compose e procedimentos de recuperação preparados. Validação de produção em aberto.

## 0.1.1 • 15/12/2026

- Corrigidas versões inexistentes em requirements.txt: fastapi 0.162.5 e uvicorn 0.54.0.
- Adaptador FastAPI validado com dependências reais em ambiente isolado.
- Docker 29.10.2 e Compose v5.8.1 instalados; pilha db, panel e backup em 127.0.0.1:8443.
- tests/browser.cjs usa Chrome do sistema e dispensa o sandbox somente como root.
- enroll: mensagem de recusa mostra o tipo da exceção.

- 15/12/2026: vínculo AMARO validado por metadados; MCP premium-olt-mcp registrado em .mcp.json com conta viewer; coleta real aguardando criação do admin.

## 0.2.0 • 15/12/2026

- Coleta da AMARO corrigida (KEX group14-sha256, parsers de TCONT e baseinfo, prompt após o paginador). 279 ONUs importadas.
- Dois ciclos independentes: estado (`interval`, padrão 900 s) e óptico (`optical_interval`, padrão 1800 s, mínimo 600 s).
- Rx de todas as ONUs com um comando por porta (`show pon power onu-rx`). Detalhes individuais em rodízio de 15 ONUs por ciclo óptico.
- Medição de cada ciclo (tabela `runs`, migração 002): duração, comandos e ocupação da OLT nas últimas 24 h.
- Progresso da importação dos detalhes e classificação do sinal (normal, crítico, não consultado, indisponível) no painel, na API e no MCP.
- `python -m premium validate` confere nomes, seriais, modelos, VLANs, perfis e templates sem expor identidades.
- tests/browser_real.cjs percorre as 18 telas com uma cópia local do inventário.

## 0.3.0 • 15/12/2026

- Histórico de Rx em camadas (bruto 7 dias, hora 90, dia 365, eventos 365), sem amostras duplicadas, com limpeza automática e medição de crescimento (migração 003).
- Gráficos por ONU de 24 h, 7 d, 30 d, 90 d e 1 ano, separando falta de leitura de LOS.
- API `rx` e `storage`, comandos `maintain` e `storage`, ferramenta MCP `get_onu_rx_history`.
- Testes de retenção em SQLite e PostgreSQL isolado. restore-drill passa a contar o histórico de Rx. Ver RETENCAO.md.
- Teste com cópia real: o servidor de teste preserva as amostras do snapshot, sem sobrepor o Rx em lote com um detalhe mais antigo.

## 0.4.0 • 16/12/2026

- Tela de autorização de ONU nova: descoberta com slot, porta e datas, "Buscar agora", modelos ordenados pelo inventário real, escolha manual, prévia em duas etapas, avisos, confirmação administrativa e auditoria (migração 004).
- Executor guardado, somente para o simulador, com conferência antes de enviar, proteção do ID de clientes existentes e interrupção em resposta inesperada. Escrita real inexistente; READ_ONLY=true.
- Verificação posterior separando autorizada, GPON, óptica e internet. Reconciliação e resolução manual de falhas parciais.
- A lista de ONUs pendentes passa a registrar primeira e última vez vista.

## 0.4.1 • 16/12/2026

- Trava por equipamento entre processos no driver SSH, com espera, para impedir sessões simultâneas fora do agendador.
- Fase 18: descoberta de ONUs validada na C300 real em modo somente leitura.

## 0.5.0 • 16/12/2026

- Reprovisionamento individual no painel (somente simulador): backup integral por leitura, prévia, confirmação, liberação temporária de um equipamento, execução conferida, retomada de falhas e auditoria (migração 005).
- Comando `python -m premium release`.
- Simulador passa a remover ONU e a aceitar o formato real das respostas da C300.

## 0.5.1 • 16/12/2026

- Leituras do reprovisionamento em segundo plano, com progresso, sem pedidos duplicados e retomada do indicador ao recarregar.
- O painel informa a versão publicada em cada resposta e se recarrega no login quando mudou; abas antigas recebem a orientação para recarregar.
- Rotas que ainda leem a OLT na própria requisição esperam até 360 s.

## 0.6.0 • 16/12/2026

- Canal de escrita controlada, fechado enquanto READ_ONLY=true; liberação temporária única para autorização e reprovisionamento (migração 006); backup antes de escrever; tolerância registrada a padrões de ONU nova; espera pela ONU; execução em segundo plano.

## 0.6.1 • 16/12/2026

- Corrigida a limpeza do paginador do driver de leitura, que apagava a indentação de linhas em respostas longas.
- Escrita exige também `PREMIUM_WRITE_TARGET`; comando `fingerprint`; consumo e recusa de liberação nos eventos; resposta inesperada registrada.
- CLAUDE.md documenta os dois canais; roteiro `ROTEIRO-TESTE-COPA1.md`.

## 0.6.2 • 16/12/2026

- Reprovisionamento: etapa de descoberta antes de recadastrar e comprovação automática de que o restante da configuração não mudou.

## 0.7.0 • 16/12/2026

- Habilitação controlada de escrita, preparada e desativada: alvo único no código, janela com prazo, somente no serviço panel; `premium write-status`.

## 0.7.1 • 16/12/2026

- Corrigido: reconhecida a resposta real da C300 a `configure terminal` (`%Info 20272 … CTRL/Z.`).

## 0.7.2 • 16/12/2026

- Corrigido o prompt do contexto OMCI da C300 (`ZXAN(gpon-onu-mng P/S/P:ID)#`); o canal se fecha em prompt inesperado.

## 0.8.0 • 16/12/2026

- Respostas reais do teste manual na C300: `.[Successful]` nos comandos de cadastro; espera da sincronização OMCI; encerramento da sessão sem salvar; simulador fiel.

## 0.8.1 • 16/12/2026

- Reprovisionamento espera a sincronização OMCI antes das linhas de serviço (erro real `%Code 63865` no switchport-bind).

## 0.9.0 • 16/12/2026 — modo operacional

- Escrita persistente por OLT; removidos o alvo fixo, a janela temporária e a liberação por terminal (`release`).
- Pela ficha de qualquer ONU: consultar e sincronizar, alterar nome/descrição, alterar velocidade, reiniciar, reprovisionar, desautorizar e restaurar.
- Backup genérico das linhas da própria ONU (279/279 aceitas), com união das quebras de 80 colunas.
- Confirmação com serial e senha; pendência bloqueia só a própria ONU; autorização interrompida vira restauração retomável.
- Migração 007. Busca automática de ONUs novas ao abrir o provisionamento.

## 0.9.1 • 16/12/2026 — desempenho

- Operações leem só a porta e o ID da ONU; fim das leituras da configuração completa e das 16 portas.
- Backup individual reaproveitado quando igual à configuração atual.
- Operações e consultas do administrador interrompem a coleta automática.
- Barra de progresso real na execução.

## 0.9.2 • 16/12/2026 — desautorização definitiva

- Desautorizar exclui a ONU da OLT e do inventário, sem backup individual nem restauração; nunca fica pendente.
- A lista de não autorizadas é atualizada em seguida e a ONU pode ser autorizada como nova.
- Backups históricos e backup diário mantidos.

## 0.9.3 • 16/12/2026 — HGU recusada com 63865-GPONRM

- Autorização recusada no switchport-bind não oferece repetição: oferece diagnóstico e Recuperar VEIP.
- Recuperar VEIP: confirmação (serial, senha, aceite do reinício), envia só o que falta, reinicia só a HGU
  e manda o bind durante o reinício; no máximo 2 reinícios por operação; nunca desautoriza.
- Confere configuração, GPON e OMCC; cadastra a ONU e a tira das não autorizadas. Navegação não é declarada.
- A pergunta do reboot respondida é somente "Confirm to reboot? [yes/no]:".

## 0.9.4 • 16/12/2026 — reprovisionamento com recuperação da VEIP

- Reprovisionar recusado com 63865 para e oferece o mesmo Recuperar VEIP (confirmação antes do reboot),
  sem nova desautorização nem novo cadastro.
- Ao concluir: GPON, OMCC e Rx na mensagem, inventário atualizado na hora. Navegação não é declarada.

## 0.9.5 • 16/12/2026 — pendências finais

- Telas e janela da ONU atualizadas após cada operação, sem recarregar; medição antiga é marcada como tal.
- Óptica: potência fora da faixa física (Rx -40 a -3 dBm, Tx -10 a +10 dBm) é descartada, não registrada.
- Renomear e reiniciar leem só o necessário (2 leituras na prévia), sem backup.
- Aviso antigo do reinício removido; "Configuração lida em" formatada.

## 0.9.6 • 16/12/2026 — acesso pelo domínio

- Host https://olt.quicks.cc aceito, além de localhost e 127.0.0.1 (sem curinga).
- Limite de tentativas pelo domínio usa o IP informado pela Cloudflare (CF-Connecting-IP).

## 1.0.0 • 18/12/2026 — primeira versão oficial

- Consolida o código validado na OLT real: desautorizar (exclusão definitiva), descoberta automática, autorizar,
  recuperação da VEIP (63865-GPONRM), reprovisionar, reiniciar e alterar nome. Alterar velocidade existe,
  mas ainda não foi testada na OLT real.
- Painel acessível por domínio próprio atrás de proxy reverso; hosts permitidos sem curinga.
- Preparação para publicação em repositório privado: .gitignore completo, .env.example fictício, auditoria
  de segredos (scripts/auditar-publicacao), guia de versionamento, commits e autenticação (docs/PUBLICACAO.md).

## Não publicada • identidade da OLT em configuração local

- Host de gerenciamento, porta, usuário SSH e impressão digital da OLT deixam de existir no código e nos scripts.
  Fontes, em ordem: `PREMIUM_OLT_CONFIG`, `config/olt-amaro.json`, vínculo no volume de segredos. Sem nenhuma,
  valores fictícios que não conectam. Arquivo inválido ou gravável por outros interrompe a subida.
- A trava "Identidade da AMARO protegida" e o pino SHA256 da chave do equipamento continuam valendo.
- A auditoria de publicação passa a barrar host, impressão digital e usuário SSH da OLT.
