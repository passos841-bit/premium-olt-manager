# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 2. AMBIENTE ATUAL

Servidor:

- Hostname: 011.
- Ubuntu 22.04.5 LTS.
- CPU: 4 vCPU.
- RAM: 9,7 GiB.
- Swap: 4 GB.
- Disco total: 34 GB.
- Espaço disponível: aproximadamente 21 GB.
- IP público: 198.51.100.43.
- Interface de rede: ens18.
- Gateway: 198.51.100.33.
- Diretório do projeto: /root/premium-olt-manager.
- Docker ainda não instalado.
- Codex instalado e autenticado.
- Modelo selecionado: GPT-6.3-Astra.
- Raciocínio: Extra high.
- Permissões: Ask for approval.

Identifique os serviços existentes antes de instalar qualquer componente.

Não interrompa serviços existentes, não atualize a distribuição Ubuntu e não reinicie o servidor sem autorização.

Avalie a utilização de um usuário de serviço dedicado sem privilégios administrativos.

## 18. ARQUITETURA DO SISTEMA

Preferencialmente utilizar:

- Python.
- FastAPI.
- React.
- TypeScript.
- PostgreSQL.
- SQLAlchemy.
- Alembic.
- Redis, caso necessário.
- Docker.
- Docker Compose.
- Nginx ou proxy reverso equivalente.
- WebSocket ou SSE.
- API REST documentada.

Avaliar compatibilidade e recursos disponíveis antes de instalar.

Utilizar versões estáveis, dependências fixadas e fontes oficiais.

O sistema final deverá funcionar independentemente do Codex.

Não depender de assinatura, API de inteligência artificial ou servidores externos para operação normal.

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

## 30. BACKUPS

Implementar:

- Backup do PostgreSQL.
- Backup das configurações da aplicação.
- Backup dos templates.
- Exportação do inventário.
- Rotação de backups.
- Verificação de integridade.
- Procedimento de restauração.
- Documentação de recuperação.

Não executar automaticamente comandos write ou alterações na OLT para produzir backups.
