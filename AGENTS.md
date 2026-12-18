# PREMIUM OLT MANAGER

Orientação para o Codex e demais agentes. É a mesma de CLAUDE.md; em caso de divergência vale CLAUDE.md.

Antes de alterar o projeto leia STATUS-PROJETO.md e SEGURANCA.md. A OLT atende clientes reais e o painel está em **modo operacional**. Operações em ONUs são iniciadas pelo administrador no navegador: ao desenvolver ou diagnosticar, use somente leituras na OLT e não execute, confirme nem retome operações em produção. Preserve rede, SmartOLT, Telnet e serviços da VPS. Use fixtures para testes e nunca cole material de autenticação em ferramentas, commits ou conversas. Não envie dados da rede a terceiros.

## Canal de leitura e canal de escrita controlada

- **Leitura** (`premium/zte/driver.py`): só comandos da lista `_READS`; não ganha comandos de configuração nem método de envio.
- **Escrita controlada** (`premium/zte/channel.py`): aberta com `READ_ONLY=false` e `PREMIUM_WRITE_OLTS`. Cada operação é presa a um equipamento (serial, porta, ID) e a uma lista fechada de comandos, depois da conferência por leitura e da senha do administrador. Sem comandos arbitrários, sem `write`, sem operações em lote. `READ_ONLY=true` desliga a escrita.

Não afrouxe essas travas. Escrita é testada somente em simuladores (`SimulatedChannel`, `tests/fake_c300.py`). Não aceite resposta de configuração da OLT que não tenha sido observada.

Use as skills em .agents/skills/ quando instaladas, ou em skills-local/. Execute `python3 -m unittest discover -v` e verifique o frontend após alterações. Grave decisões, evidências, pendências e comando de retomada em STATUS-PROJETO.md. Use `scripts/git-local` para checkpoints quando .git estiver indisponível. Não publique por conta própria: o envio ao GitHub só ocorre a pedido do administrador, depois de `scripts/auditar-publicacao`, pelo roteiro de docs/PUBLICACAO.md. Commits em português, descritivos, com o trailer de quem os produziu (ver docs/PUBLICACAO.md).
