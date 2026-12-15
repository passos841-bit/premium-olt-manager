# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 28. SEGURANÇA OBRIGATÓRIA

A OLT AMARO é um equipamento de produção que atende centenas de clientes.

É proibido durante o desenvolvimento:

- Reiniciar a OLT.
- Reiniciar placas.
- Reiniciar ONUs.
- Excluir ONUs.
- Alterar clientes existentes.
- Desativar portas.
- Ativar portas desativadas.
- Modificar VLANs.
- Modificar uplinks.
- Alterar perfis existentes.
- Alterar usuários da OLT.
- Alterar VPNs.
- Alterar configurações do MikroTik.
- Alterar BGP.
- Alterar PPPoE.
- Alterar o failover.
- Desativar SSH ou Telnet.
- Modificar a integração original do SmartOLT.

Implementar READ_ONLY habilitado por padrão.

Utilizar lista explícita de comandos de leitura permitidos no executor.

Bloquear comandos de configuração e alterações no backend, não somente na interface.

Não considerar a seleção Ask for approval como substituição dos controles de segurança da aplicação.

A execução real de provisionamento deverá exigir liberação posterior do administrador e aprovação específica da operação.

Testar comandos de escrita exclusivamente em simuladores e fixtures nesta fase.

## 29. SEGURANÇA DA VPS

A VPS possui IP público.

Nas últimas verificações:

- UFW inativo.
- iptables INPUT ACCEPT.
- iptables FORWARD ACCEPT.
- iptables OUTPUT ACCEPT.
- nftables sem regras.

Não expor PostgreSQL, Redis, MCP ou serviços administrativos diretamente à internet.

Manter serviços internos vinculados a interfaces privadas ou localhost.

Implementar:

- Autenticação.
- Senhas armazenadas com hash seguro.
- Controle de acesso por função.
- Proteção contra força bruta.
- Gerenciamento seguro de sessões.
- Validação de parâmetros.
- Proteção contra injeção de comandos.
- Auditoria.
- Proteção das credenciais SSH.
- Gestão segura de secrets.

Propor regras de firewall da VPS e solicitar aprovação antes de aplicá-las, preservando SSH administrativo, WireGuard e serviços existentes.

Não enfraquecer a configuração SSH global.
