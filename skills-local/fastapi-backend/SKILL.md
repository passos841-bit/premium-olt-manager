---
name: fastapi-backend
description: Adicionar rotas autenticadas e revisar limites da API local.
---

# fastapi-backend

Declare o contrato da rota em docs/contract.md, defina o papel mínimo no serviço e valide as chaves antes de acionar o banco. Use o adaptador FastAPI para transportar a resposta. Não inclua detalhes de exceções de rede no JSON.

## Caso de validação

Teste GET /api/me antes e depois do logout. Em POST /api/simulate, verifique a negação para viewer e token CSRF divergente, inclusive quando o payload seria válido.

Consulte [referências operacionais](references/operacao.md) para os dados históricos e limites aplicáveis. Na raiz do projeto, confira também premium/web.py e https://fastapi.tiangolo.com/.
