# PREMIUM OLT MANAGER

Gerência GPON em português para a ZTE C300. A aplicação reúne inventário, coleta de estados e potência, histórico, alarmes, simulação de autorização, perfis de acesso e auditoria. O funcionamento normal dispensa APIs externas, IA e assinatura SmartOLT.

**Estado em 15/12/2026** — código implementado e instalado em laboratório local. A integração com a AMARO de produção, o PostgreSQL, a inicialização por Docker e o teste visual em navegador ainda aguardam validação. Não há painel publicado. As 279 ONUs mencionadas nos documentos são uma referência histórica fornecida pelo operador.

## Começar no laboratório

Com Python 3.10 ou superior, pexpect, PyYAML, OpenSSH client, OpenSSL e Node 22 disponíveis, use os comandos abaixo na raiz. O instalador cria uma cópia local, inicializa SQLite e mantém a coleta externa desabilitada. A base fica fora do Git. Não há login predefinido.

```sh
scripts/install-lab
scripts/lab status
python3 -m unittest discover -v
node tests/frontend.test.mjs
scripts/lab backup
```

O laboratório instalado oferece a CLI e o núcleo do serviço. A interface HTTPS usa FastAPI e Uvicorn. O [guia de instalação](INSTALACAO.md) descreve dependências, criação segura da primeira conta, certificado, túnel e início de coleta. As telas leem exclusivamente o backend. Dados sintéticos só entram nos testes e recebem indicação de simulação.

## Navegação

- [Status, evidências e pendências](STATUS-PROJETO.md) e [escopo](PROJETO.md)
- [Arquitetura](ARQUITETURA.md), [contrato interno](docs/contract.md) e [API REST](docs/API.md)
- [Segurança e proposta de firewall](SEGURANCA.md), [MCP local](docs/MCP.md) e [recuperação](BACKUP-RESTAURACAO.md)
- [Inventário histórico](INVENTARIO-OLT.md), [perfis em JSON](PERFIS-GPON.json), [CLI ZTE](COMANDOS-ZTE.md) e [provisionamento](PROVISIONAMENTO.md)
- [Testes](PLANO-TESTES.md), [versões](CHANGELOG.md) e [orientação de desenvolvimento](AGENTS.md)

## Limites de operação

A AMARO inicia com coleta desligada e estado desconhecido. O processo só abre SSH após vínculo local dos segredos, verificação de chave e habilitação da leitura no cadastro. A implantação roda em modo operacional: o administrador autoriza, desautoriza, restaura e altera ONUs pelo navegador, um equipamento por vez, com backup, senha e auditoria (ver SEGURANCA.md). READ_ONLY=true desliga a escrita. A prévia gera texto e uma reserva temporária local.

A sessão de desenvolvimento protegeu .git e .agents contra gravação. Use `scripts/git-local log --oneline` para ver a história em .local-history. Execute `scripts/install-skills` em contexto com acesso de escrita a .agents para instalar as 14 skills de skills-local. Não publique este repositório nem os inventários.
