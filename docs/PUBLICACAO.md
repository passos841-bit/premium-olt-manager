# Publicação, versionamento e integração com GitHub

Repositório **privado**: `passos841-bit/premium-olt-manager`. Nada é enviado sem pedido do administrador e sem a auditoria limpa.

## 1. Auditoria antes de publicar

```sh
scripts/auditar-publicacao            # Gitleaks (histórico + arquivos) e verificações próprias, saída censurada
```

Ferramenta: Gitleaks de https://github.com/gitleaks/gitleaks/releases, com checksum conferido (versão e hash em `docs/GITLEAKS.md`; `GITLEAKS=/caminho/gitleaks`
se não estiver no PATH). O script sai com erro se achar chave privada, token, URL de banco com senha, e-mail, ou se um
valor da lista `scripts/auditar-publicacao` (IPs públicos, VPN, serials reais) voltar ao texto. Nunca imprime o valor encontrado.

## 2. Versionamento semântico

`MAIOR.MENOR.CORREÇÃO`, arquivo `VERSION`, tags anotadas `vX.Y.Z`, notas em `CHANGELOG.md`.

- **CORREÇÃO**: conserto sem mudar comportamento operacional.
- **MENOR**: função nova ou melhoria compatível (ex.: velocidade validada na OLT real).
- **MAIOR**: mudança incompatível (banco, API, travas de escrita).
- A primeira versão oficial é **v1.0.0**. Uma versão só recebe tag depois de testes (`python3 -m unittest discover -v`, `node --test tests/frontend.test.mjs`) e da auditoria limpa.

```sh
echo 1.0.1 > VERSION   # e a entrada correspondente no CHANGELOG.md
git commit -am "Versão 1.0.1: resumo"
git tag -a v1.0.1 -m "Versão 1.0.1"
```

A imagem Docker (`premium-olt-manager:0.1.0` no compose) não segue esta tag: mudar o rótulo exige reconstruir e recriar o painel e só deve ser feito em manutenção combinada.

## 3. Commits (Codex e Claude)

- Português, no imperativo ou descritivo: primeira linha até ~72 caracteres dizendo o que mudou e por quê; corpo opcional com evidências (testes executados, o que **não** foi feito na OLT).
- Um assunto por commit; testes e documentação no mesmo commit da mudança.
- Quem produziu a mudança entra em trailer: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` para o Claude; para o Codex, `Co-Authored-By: Codex <noreply@openai.com>`. Mudança do próprio administrador, sem trailer.
- Nunca em commit: senhas, tokens, chaves, backups, evidências de operação, nomes ou serials de clientes.
- Registre decisões e o comando de retomada em `STATUS-PROJETO.md`. Os dois agentes seguem `CLAUDE.md`/`AGENTS.md`.
- `docs/CHECKPOINTS.md` (na cópia publicada) liga cada checkpoint antigo ao commit publicado e à ferramenta de origem.

## 4. Autenticação sem token no código

Preferida: **chave de implantação SSH** do repositório (acesso só a ele).

1. A chave pública fica em `~/.ssh/premium_olt_github_v2.pub` (a v1 foi descartada: o GitHub não aceita a mesma chave em dois lugares, então cada repositório novo pede uma chave nova). No GitHub: repositório → Settings → Deploy keys → Add deploy key → cole a chave → marque *Allow write access*.
2. O repositório publicado usa `core.sshCommand` com essa chave e um `known_hosts` próprio (`~/.ssh/premium_olt_github_known_hosts`), sem tocar em `~/.ssh/config`.
3. Remoto sempre sem credencial na URL: `git@github.com:passos841-bit/premium-olt-manager.git`.

Alternativa: GitHub CLI (`gh auth login --git-protocol ssh`), que guarda o token no próprio `gh`, nunca no repositório. Não embutir usuário e token em URLs https.

## 5. Publicar

```sh
scripts/publicar            # confere auditoria, remoto e tag; mostra o que seria enviado e pede confirmação
```

O script não envia nada se a auditoria falhar, se houver alterações não commitadas, ou se o remoto contiver credencial.
