# PREMIUM OLT MANAGER

Gerência GPON em português para a ZTE C300. A aplicação reúne inventário, coleta de estados e potência, histórico, alarmes, simulação de autorização, perfis de acesso e auditoria. O funcionamento normal dispensa APIs externas, IA e assinatura SmartOLT.

**Versão 1.0.0** (ver [CHANGELOG](CHANGELOG.md)). Em operação na OLT ZTE C300 de um provedor, em modo operacional: desautorizar (exclusão definitiva), descoberta automática, autorizar, recuperação da VEIP, reprovisionar, reiniciar e alterar nome estão validados na OLT real. Alterar velocidade ainda não foi testada. Os inventários e números citados nos documentos são do ambiente de origem e aparecem com valores fictícios nesta cópia.

## Começar no laboratório

Com Python 3.10 ou superior, pexpect, PyYAML, OpenSSH client, OpenSSL e Node 22 disponíveis, use os comandos abaixo na raiz. O instalador cria uma cópia local, inicializa SQLite e mantém a coleta externa desabilitada. A base fica fora do Git. Não há login predefinido. Copie `.env.example` para `.env` para ajustar a porta e a escrita.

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
- [Testes](PLANO-TESTES.md), [versões](CHANGELOG.md), [publicação, versionamento e commits](docs/PUBLICACAO.md) e orientação aos agentes ([Claude](CLAUDE.md), [Codex](AGENTS.md))

## Limites de operação

A AMARO inicia com coleta desligada e estado desconhecido. O processo só abre SSH após vínculo local dos segredos, verificação de chave e habilitação da leitura no cadastro. A implantação roda em modo operacional: o administrador autoriza, desautoriza, restaura e altera ONUs pelo navegador, um equipamento por vez, com backup, senha e auditoria (ver SEGURANCA.md). READ_ONLY=true desliga a escrita. A prévia gera texto e uma reserva temporária local.

## Repositório

Repositório privado. A história local fica em `.local-history` quando `.git` não está disponível: use `scripts/git-local log --oneline`. Execute `scripts/install-skills` com acesso de escrita a `.agents` para instalar as 14 skills de `skills-local`. Antes de qualquer envio ao GitHub rode `scripts/auditar-publicacao` e siga [docs/PUBLICACAO.md](docs/PUBLICACAO.md). Nunca versione `.env`, segredos, backups ou evidências de operação.
