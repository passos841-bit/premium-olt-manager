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
