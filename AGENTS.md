# PREMIUM OLT MANAGER

Antes de alterar o projeto leia STATUS-PROJETO.md e SEGURANCA.md. A OLT atende clientes reais. Mantenha o executor estritamente limitado às leituras explicitamente comprovadas. Preserve rede, SmartOLT, Telnet e serviços da VPS. Não ative portas, altere configurações nem tente provisionar, mesmo em caso de falha. Use fixtures para testes e nunca cole material de autenticação em ferramentas, commits ou conversas. Não envie dados da rede a terceiros.

Use as skills em .agents/skills/ quando instaladas, ou em skills-local/ neste ambiente restrito. Execute `python3 -m unittest discover -v` e verifique o frontend após alterações. Grave decisões, evidências, pendências e comando de retomada em STATUS-PROJETO.md. Use `scripts/git-local` para checkpoints locais quando .git estiver indisponível. Não publique.
