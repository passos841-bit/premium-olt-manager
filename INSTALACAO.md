# Instalação privada


## Identidade local da OLT

Host de gerenciamento, porta, usuário SSH e impressão digital da chave do equipamento não ficam no Git. Copie `config/olt-amaro.example.json` para `config/olt-amaro.json` (modo 0600), preencha com os valores reais e só então rode `scripts/enroll-amaro`, que confere a chave em `known_hosts` contra essa impressão digital. Em instalações já vinculadas, o painel lê os mesmos valores do `identity.json` do volume de segredos. Outro local: `PREMIUM_OLT_CONFIG=/caminho/arquivo.json`.

## O que já foi feito

No host 011 o instalador de laboratório preparou .state/current e .state/local.sqlite3. O comando `scripts/lab status` deve exibir a AMARO desabilitada até o cadastro seguro. O diretório de dados é 0700, o banco local é 0600 e não há conta padrão. A cópia de laboratório é independente de Docker. Atualize-a com `scripts/install-lab` depois de mudar o código. Essa cópia não inicia servidor nem coleta automática. Os testes exercitam o código da árvore de trabalho.

Docker, imagens, inicialização de serviços, acesso por túnel e importação reais ainda não foram executados. Esta sessão não tem rede de host, acesso ao systemd, mapeamento dos UIDs de serviço nem permissão para instalar componentes do sistema. Não fornecer credenciais neste chat.

## Verificações no host antes da implantação

1. Entrar por SSH administrativo já configurado e manter a sessão original aberta. Executar `scripts/diagnostico` e confirmar PM2, SSH, WireGuard e demais serviços em execução. Conferir disponibilidade de 127.0.0.1:8443, recursos, portas, rotas e eventuais sobreposições de sub-redes das pontes.
2. Comparar os horários de handshake, rota /32 e fingerprint com INVENTARIO-OLT.md. A ausência de wg-amaro em um namespace isolado não permite concluir que a VPN caiu. Não alterar rede para resolver sintomas do isolamento.
3. Examinar a [instalação oficial do Docker para Ubuntu](https://docs.docker.com/engine/install/ubuntu/) e os [efeitos da publicação de portas](https://docs.docker.com/engine/network/port-publishing/). Exigir versão estável atual do Engine, pelo menos 28, e plugin Compose v2 compatível com service_completed_successfully. Compatibilizar com SSH, PM2 e WireGuard antes de qualquer mudança de infraestrutura. Não executar atualização da distribuição, remoção de pacotes conflitantes nem reinicialização.
4. A instalação do daemon e a criação de redes Docker podem alterar filtros, NAT e encaminhamento no host. Submeter o impacto e a proposta de SEGURANCA.md à aprovação do administrador. Sem essa liberação, manter o laboratório offline. Não habilitar UFW ou mudar regras da VPS automaticamente.

## Preparar Docker após liberação de infraestrutura

Usar o repositório oficial assinado de Docker para Jammy, verificar as versões com `apt-cache policy docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin` e simular a instalação com `apt-get -s install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin`. Interromper se a simulação propuser remoções ou intervenção em serviços preexistentes. Registrar as versões escolhidas e instalar o conjunto aprovado pelo procedimento do fornecedor. Não usar script remoto canalizado ao shell.

A aplicação não exige associação de operadores ao grupo docker. Os serviços de aplicação rodam sob UID/GID 10001, conta premium sem shell. O inicializador prepare usa root apenas dentro de um contêiner efêmero sem rede, com permissões de criação e atribuição de volumes. O PostgreSQL da imagem Debian usa o UID esperado 999. Antes do primeiro bootstrap, confirmar com `docker run --rm --network none --entrypoint id postgres:17.12-trixie -u postgres`. Se diferente, adequar premium/bootstrap.py e testar antes de instalar. Não copiar chaves privadas SSH para a imagem.

## Subir em loopback

No diretório do projeto, conferir `.env.example`. A pilha usa PANEL_PORT, READ_ONLY=false e PREMIUM_WRITE_OLTS=amaro (modo operacional; READ_ONLY=true desliga a escrita). Não há campo de senha no arquivo. O contexto Docker exclui dados de execução, configurações locais, testes, documentos de rede e histórico Git.

```sh
docker version
docker compose version
docker compose config --quiet
docker compose build --pull panel
docker compose up -d db panel backup
docker compose ps -a
docker compose exec panel python -m premium status
docker compose exec panel python -m premium admin administrador
docker compose exec panel openssl x509 -in /run/premium/localhost.crt -noout -fingerprint -sha256 -dates
```

A senha administrativa deve ser informada somente no terminal privado, sem eco. Usar 14 a 128 caracteres. Os valores gerados para PostgreSQL, TLS e, opcionalmente, MCP ficam em volumes privados. O bootstrap aborta ao detectar credenciais divergentes. O PostgreSQL cria papel da aplicação sem superusuário no primeiro início de um volume vazio. Inspecione erros da primeira inicialização antes de repetir. Não apague volumes como tentativa de conserto.

A política restart unless-stopped cobre db, panel e backup. Registrar no host a situação de `systemctl is-enabled docker`, estado de saúde e listeners depois da subida. Não testar reiniciando a VPS. A saída de prepare com código zero é esperada. O healthcheck do painel consulta /health via HTTPS e confirma acesso às migrações. O healthcheck do backup acompanha a idade da última cópia.

## Abrir o painel

Na estação do operador, usando um alias SSH administrativo já confiável da VPS, estabelecer o túnel abaixo, substituindo apenas o alias. O alias olt-amaro aponta para a OLT e não serve para este túnel.

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8443:127.0.0.1:8443 ALIAS_ADMINISTRATIVO_DA_VPS
```

Abrir https://127.0.0.1:8443. Validar o certificado local com a impressão SHA-256 obtida no servidor por canal administrativo independente. Exportar somente o certificado público pelo canal confiável se necessário. Usar confiança restrita à estação autorizada, com renovação antes dos 365 dias. Não desligar a verificação TLS, publicar a porta em 0.0.0.0 no host ou habilitar redirecionamento público. A porta 8443 do contêiner só é mapeada para 127.0.0.1 da VPS.

## Vínculo AMARO e primeira coleta

- A identidade da AMARO é fixa. O script `scripts/enroll-amaro` seleciona somente a linha pública RSA de known_hosts, confere o pin fornecido e monta essa linha no contêiner administrativo temporário. Execute no TTY da VPS sem gravação de sessão. O programa pede a senha de login e a de enable com eco suprimido. Nunca informar valores em flags, .env, arquivos versionados ou mensagens. Ele recusa substituir vínculos existentes. Essa etapa não abre conexão SSH.
- Conferir capacidade de IDs, classe, limiares, tempos e compatibilidade no painel. O vínculo não habilita a leitura. A ativação de coleta na página OLTs inicia consultas periódicas, sempre através do driver protegido. A opção é uma configuração interna do aplicativo.
- Conferir `docker compose exec panel python -m premium status` e, após a primeira coleta consistente, `docker compose exec panel python -m premium compare`. A segunda consulta confronta a base com a referência local, sem executar SSH. Revisar diferenças e aguardar a varredura dos detalhes. Se houver falha, preservar o banco, analisar os formatos em laboratório e não presumir que a contagem histórica esteja atual.
- Para outra C300, cadastrar com a coleta desligada, obter a linha de chave pública já confirmada pelo responsável e executar `docker compose run --rm --no-deps -v /caminho/linha-publica:/run/known_hosts:ro provision-secrets device ID_DA_OLT`. O arquivo deve ser legível pelo UID de serviço e conter só a linha pública. A opção legada não deve ser herdada automaticamente.
- Uma credencial exposta exige procedimento coordenado com o responsável pelo equipamento. Esta versão não oferece rotação de senha da OLT. Nenhum comando de alteração é enviado por scripts de instalação ou backup.

## Histórico e skills

`scripts/git-local` seleciona a história local alternativa. Em uma sessão com permissão normal, se .git estiver genuinamente ausente no host, é possível promover o histórico preservando o original com `cp -a .local-history .git`. Se já existir um repositório, não o sobrescrever. Comparar o histórico e integrar o bundle privado em repositório separado. Instalar as skills com `scripts/install-skills`. O instalador compara arquivos preexistentes e interrompe em divergências.
