# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 5. INFRAESTRUTURA VPN JÁ CONFIGURADA

Existe uma VPN WireGuard operacional entre a VPS e a CCR AMARO.

VPS:

- Interface: wg-amaro.
- IP VPN: 10.99.0.1/30.
- Porta UDP: 51820.
- Serviço: wg-quick@wg-amaro.
- Inicialização automática habilitada.
- Arquivo: /etc/wireguard/wg-amaro.conf.
- MTU: 1420.

MikroTik:

- Nome: MikroTik-AMARO.
- RouterOS: 7.22.3.
- Interface WireGuard: WG-PREMIUM-OLT.
- IP VPN: 10.99.0.2/30.
- Porta UDP: 51821.
- Keepalive: 25 segundos.
- IP público observado: 198.51.100.25.

Roteamento:

- Destino 192.0.2.10/32 através de wg-amaro.
- NAT específico no MikroTik.
- Origem apresentada à OLT: 192.0.2.11.
- Firewall permite SSH TCP 22 e ICMP para a OLT.
- Outros acessos iniciados pela VPS através da VPN estão bloqueados.

Testes concluídos:

- Handshake WireGuard: sucesso.
- Ping VPS até MikroTik: 1,077 ms.
- Ping VPS até OLT: 1,521 ms.
- Perda de pacotes: 0%.
- SSH direto da VPS até a OLT: sucesso.

A VPN original SmartOLT-VPN continua existente e deve ser preservada.

Não modificar a VPN, firewall, NAT, roteamento, BGP, failover, PPPoE ou configurações do MikroTik.

## 6. OLT DE PRODUÇÃO

- Nome: OLT-ZTE-COND-AMARO.
- Fabricante: ZTE.
- Modelo: C300.
- Hostname CLI: ZXAN.
- Versão registrada na configuração: V4.8.35.
- IP: 192.0.2.10.
- Porta SSH: 22.
- Usuário: usuario-olt.
- Autenticação: senha.
- Modo privilegiado: enable.
- Telnet também habilitado, preservar.
- Aproximadamente 279 ONUs autorizadas.

O acesso SSH já foi validado.

Comando simplificado:

    ssh olt-amaro

Configuração existente:

    /root/.ssh/olt-amaro.conf

Parâmetros:

    Host olt-amaro
        HostName 192.0.2.10
        User zte
        Port 22
        ConnectTimeout 10
        HostKeyAlgorithms +ssh-rsa
        Ciphers +aes128-cbc
        StrictHostKeyChecking yes
        ServerAliveInterval 15
        ServerAliveCountMax 3

A configuração principal do SSH inclui esse arquivo.

A impressão digital RSA registrada é:

    SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA

Preservar a verificação da chave do servidor.

Não habilitar algoritmos legados globalmente.

Solicite as senhas de autenticação e enable através de mecanismo seguro quando necessário.

Não registrar senhas no código, Git, logs, relatórios ou prompts.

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

## 34. CRITÉRIOS DE ACEITAÇÃO

O sistema somente poderá ser considerado concluído quando:

- Estiver instalado e funcionando.
- Possuir interface web acessível de forma segura.
- Importar os clientes reais da OLT.
- Identificar novas ONUs pendentes.
- Exibir modelos e perfis existentes.
- Exibir estados operacionais.
- Exibir informações ópticas.
- Possuir banco de dados persistente.
- Possuir autenticação.
- Possuir controle de acesso.
- Possuir auditoria.
- Possuir simulador de provisionamento.
- Possuir testes automatizados.
- Possuir backups verificáveis.
- Possuir documentação.
- Possuir inicialização automática.
- Funcionar sem SmartOLT.
- Funcionar sem depender do Codex.
- Preservar todos os clientes existentes.

Não declarar funcionalidades concluídas sem apresentar evidências reais.
