---
name: cybersecurity
description: Revisar permissões, sessões, credenciais e registros locais.
---

# cybersecurity

Trace cada ação do navegador ou MCP até o método de serviço e o executor. Valide autorização no servidor, sessão revogável, limite de tentativas e mensagens de falha genéricas. Revise o contexto de build e arquivos preparados para commit. Evite capturar valores de credenciais em testes.

## Caso de validação

Um viewer sem permissão deve receber 403 mesmo chamando o backend diretamente. Uma conta desativada perde sessões existentes. Valide que nenhum dado de senha apareça na auditoria.

Consulte [referências operacionais](references/operacao.md) para os dados históricos e limites aplicáveis. Na raiz do projeto, confira também SEGURANCA.md e https://cheatsheetseries.owasp.org/.
