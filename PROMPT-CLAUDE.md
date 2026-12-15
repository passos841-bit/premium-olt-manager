# CONTINUAÇÃO DO PREMIUM OLT MANAGER

Assuma a continuidade integral do projeto desenvolvido anteriormente pelo OpenAI Codex.

Leia os seguintes arquivos:

- PROMPT-CODEX.md
- CLAUDE.md
- AGENTS.md
- STATUS-PROJETO.md
- INSTALACAO.md
- ARQUITETURA.md
- SEGURANCA.md
- PLANO-TESTES.md
- INVENTARIO-OLT.md
- COMANDOS-ZTE.md
- PROVISIONAMENTO.md

Analise o código existente e preserve todas as funcionalidades já implementadas.

Não reinicie o projeto do zero.

## Ferramentas disponíveis

As 14 Skills especializadas já estão instaladas em .claude/skills/.

MCPs conectados:

- Context7.
- Playwright.
- Claude Docs.

Utilize essas ferramentas durante o desenvolvimento.

O MCP personalizado premium-olt-mcp já foi desenvolvido, mas depende da instalação e funcionamento do Docker Compose.

## Estado atual

O Codex informou:

- 64 testes Python aprovados.
- 10 testes frontend aprovados.
- 18 páginas de interface desenvolvidas.
- Backend desenvolvido.
- Driver SSH ZTE desenvolvido.
- Simulador GPON desenvolvido.
- Backup e restauração SQLite testados.
- MCP personalizado desenvolvido.
- Dockerfile e compose.yaml criados.
- Certificado TLS testado em laboratório.

Pendências:

- Docker.
- Docker Compose.
- PostgreSQL.
- Dependências reais do backend.
- Testes visuais com navegador.
- Implantação dos serviços.
- Comunicação do aplicativo com a OLT real.
- Importação dos clientes reais.

## Infraestrutura

Servidor Ubuntu 22.04.5 LTS.

IP público: 198.51.100.43.

CPU: 4 vCPU.

RAM: 9,7 GiB.

Diretório: /root/premium-olt-manager.

SSH administrativo da VPS: TCP 55291.

WireGuard: UDP 51820.

Interface VPN: wg-amaro.

IP VPN da VPS: 10.99.0.1.

IP VPN do MikroTik: 10.99.0.2.

OLT ZTE C300: 192.0.2.10.

A VPN está funcionando e a OLT responde com latência média de 1,32 ms, sem perda de pacotes.

O comando ssh olt-amaro funciona.

Não modificar essas configurações.

## Etapas prioritárias

1. Revisar o código existente.
2. Preservar os checkpoints e criar um backup seguro do projeto.
3. Validar as 14 Skills.
4. Validar os MCPs.
5. Verificar as versões das dependências nos repositórios oficiais.
6. Corrigir dependências inexistentes ou incompatíveis.
7. Revisar Dockerfile e compose.yaml.
8. Preparar instalação do Docker e Docker Compose.
9. Solicitar aprovação para alterações de infraestrutura.
10. Configurar PostgreSQL.
11. Executar todos os testes automatizados.
12. Instalar navegador compatível com Playwright.
13. Iniciar backend e frontend.
14. Validar o painel HTTPS.
15. Testar todas as páginas e funcionalidades.
16. Preparar cadastro seguro das credenciais da OLT.
17. Validar comunicação dos containers com a VPN.
18. Importar as ONUs reais em modo somente leitura.
19. Comparar inventário real com as 279 ONUs históricas.
20. Validar modelos, VLANs, perfis, estados e potência óptica.
21. Cadastrar o MCP personalizado no Claude Code após validar suas permissões.
22. Testar backups e restauração.
23. Finalizar documentação e implantação.

## Segurança

Preservar os serviços existentes da VPS.

Portas utilizadas por serviços existentes:

- 80.
- 443.
- 5454.
- 8484.
- 55291.

O painel está previsto para HTTPS privado em 127.0.0.1:8443.

Não expor o painel, PostgreSQL ou MCP diretamente à internet.

Não alterar firewall, rotas, VPN ou serviços externos ao projeto sem aprovação.

Não modificar o MikroTik.

Não modificar a OLT.

Não alterar clientes existentes.

Não reiniciar equipamentos.

Não executar comandos de escrita na OLT.

Manter READ_ONLY=true.

Não armazenar credenciais em Git, logs ou prompts.

Solicitar senhas somente através de mecanismos seguros com entrada sem eco.

## Execução

Trabalhe com autonomia nas tarefas de desenvolvimento, revisão, testes e correção de código.

Utilize agentes especializados quando disponíveis.

Evite desperdiçar tokens refazendo funcionalidades existentes.

Priorize colocar o painel em funcionamento real e validar a integração com a OLT.

Não entregue somente planejamento.

Execute as etapas autorizadas e apresente evidências reais dos resultados.

Atualize STATUS-PROJETO.md e CHANGELOG.md continuamente.

Não declare concluído aquilo que não foi testado.

Continue exatamente de onde o Codex parou.

INICIE AGORA.
