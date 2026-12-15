# Backup e recuperação

## Conteúdo e limites

Cada conjunto privado em disco contém banco, settings.json com configurações das OLTs, inventory.json com inventário e amostras recentes, templates.json, implementação versionada plans.py e manifest.json com tamanho e SHA-256. Os JSON refletem consultas realizadas após a cópia transacional e podem diferir do banco se uma coleta terminar nesse intervalo. O banco é a fonte para restauração. Os arquivos contêm dados de clientes e hashes de contas. Não compartilhe, publique ou registre esses dados.

O backup não lê senhas SSH, chaves TLS ou autenticação do MCP. Sessões, tentativas e reservas transitórias são excluídas do dump. Conservar à parte o código da versão, o arquivo privado de parâmetros de implantação e um procedimento seguro de recadastro dos segredos. Os checksums detectam corrupção acidental. Não comprovam autoria diante de adulteração do conjunto inteiro. Proteger o volume, manter cópia cifrada fora da VPS em destino autorizado e verificar a origem antes de restaurar. Nenhum dado foi transmitido nesta execução.

## PostgreSQL da implantação

O serviço backup verifica a necessidade de cópia a cada 15 minutos e cria o primeiro conjunto assim que estiver pronto. A partir daí o intervalo é de aproximadamente 24 horas. A rotação conserva os sete conjuntos válidos mais recentes do mesmo backend. Conjuntos inconsistentes ficam para revisão. O diretório só recebe o nome final após a verificação. A tela Backups exibe a verificação da criação, invalidada quando tamanho ou horário mudam. Para verificar novamente os bytes, use o comando verify.

```sh
docker compose exec -T backup python -m premium backup
docker compose exec -T backup python -m premium verify /run/backups/NOME_DO_CONJUNTO
scripts/restore-drill NOME_DO_CONJUNTO
```

O backup usa pg_dump em formato custom e pg_restore --list além do SHA-256. O ensaio scripts/restore-drill recebe somente nomes no formato gerado. Ele verifica os arquivos e restaura em um novo contêiner temporário PostgreSQL sem rede, imprime contagens, confirma ausência de sessões e reservas e remove apenas o contêiner do ensaio. Reservar memória e disco para esse ensaio. Não foi executado aqui por falta de Docker. Ver [pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) e [pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html).

## Recuperar em ambiente novo

1. Registrar incidente, versão do código e conjunto pretendido. Preservar a instância anterior. Separar o conjunto confiável e verificar sua integridade. Nunca restaurar por cima do banco em uso ou executar código Python extraído diretamente de um backup.
2. Com autorização para criar infraestrutura isolada, usar uma cópia do projeto na versão correspondente e um nome Compose novo, sem volumes anteriores. O arquivo de exemplo `.env` não contém credenciais. Não instalar vínculos SSH nesse ambiente. Definir uma porta local livre, por exemplo 9443. O código abaixo supõe um banco novo e o dump verificado no caminho local indicado.

```sh
export PANEL_PORT=9443
docker compose -p premium-recuperacao up -d db
docker compose -p premium-recuperacao ps -a
docker compose -p premium-recuperacao exec -T db pg_restore --no-owner --no-acl --exit-on-error --single-transaction -U premium -d premium < /CAMINHO/VERIFICADO/database.dump
docker compose -p premium-recuperacao exec -T db psql -U premium -d premium -v ON_ERROR_STOP=1 <<'SQL'
BEGIN;
UPDATE olts SET status='unknown', settings=jsonb_set(settings::jsonb, '{enabled}', 'false'::jsonb)::text;
DELETE FROM sessions;
DELETE FROM attempts;
DELETE FROM reservations;
COMMIT;
SELECT count(*) AS registros FROM onus;
SQL
docker compose -p premium-recuperacao up -d panel
docker compose -p premium-recuperacao exec panel python -m premium status
```

3. Confirmar que a pilha nova usa volumes distintos antes do pg_restore, e que o banco atingiu healthy. Se qualquer comando falhar, não prosseguir para a próxima etapa. O script de SQL acima é exclusivo da cópia de recuperação. Ele invalida estados atuais e desliga a coleta para impedir que a cópia abra uma segunda sessão na OLT.
4. Verificar acesso administrativo por túnel e certificado próprio, catálogo de OLTs, históricos, modelos e relatórios sem contato com a rede GPON. Conferir autenticação da conta administrativa e revogar contas comprometidas. Não executar dois coletores no mesmo equipamento. A troca de ambiente ativo e o recadastro de segredos exigem janela e decisão do administrador. Preservar a instância anterior até o aceite.

## Laboratório SQLite

```sh
scripts/lab backup
scripts/lab verify "$PWD/.state/backups/NOME_DO_CONJUNTO"
scripts/lab restore-local "$PWD/.state/backups/NOME_DO_CONJUNTO" "$PWD/.state/recuperado.sqlite3"
PREMIUM_SQLITE="$PWD/.state/recuperado.sqlite3" python3 -m premium status
```

A restauração exige caminho novo. A verificação inclui integrity_check e foreign_key_check. Na cópia as coletas são desligadas e as OLTs ficam com estado desconhecido. O ensaio nesta VPS foi realizado nesse formato. Nenhuma etapa de backup executa comandos na OLT.
