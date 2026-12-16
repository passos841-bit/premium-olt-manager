# PREMIUM OLT MANAGER

Antes de alterar o projeto leia STATUS-PROJETO.md e SEGURANCA.md. A OLT atende clientes reais. Mantenha o executor estritamente limitado às leituras explicitamente comprovadas. Preserve rede, SmartOLT, Telnet e serviços da VPS. Não ative portas, altere configurações nem tente provisionar, mesmo em caso de falha. Use fixtures para testes e nunca cole material de autenticação em ferramentas, commits ou conversas. Não envie dados da rede a terceiros.

## Canal de leitura e canal de escrita controlada

As proteções acima continuam valendo. O projeto tem dois canais separados:

- **Leitura** (`premium/zte/driver.py`): é "o executor" citado acima. Só comandos da lista `_READS`; não ganha comandos de configuração nem método de envio.
- **Escrita controlada** (`premium/zte/channel.py`): código separado, **fechado em produção**. O único equipamento aceito está no código (`premium/writegate.py`: AMARO, copa.1, MSTC0000A001, 1/8/16, ID 7). Só abre com `READ_ONLY=false`, `PREMIUM_WRITE_TARGET` repetindo esse alvo e `PREMIUM_WRITE_UNTIL` em até 4 horas, para uma operação com backup, confirmação administrativa e liberação de uso único criada no servidor.

Não remova nem afrouxe essas travas, não troque o alvo autorizado, não defina essas variáveis na implantação e não crie liberações em produção sem autorização específica do administrador para aquele equipamento e aquela janela. Autorização de uma fase não vale para a seguinte; preparar a habilitação não é autorização para ativá-la. Escrita é testada somente em simuladores (`SimulatedChannel`, `tests/fake_c300.py`). Roteiro e comandos de ativação em `ROTEIRO-TESTE-COPA1.md`.

Use as skills em .agents/skills/ quando instaladas, ou em skills-local/ neste ambiente restrito. Execute `python3 -m unittest discover -v` e verifique o frontend após alterações. Grave decisões, evidências, pendências e comando de retomada em STATUS-PROJETO.md. Use `scripts/git-local` para checkpoints locais quando .git estiver indisponível. Não publique.
