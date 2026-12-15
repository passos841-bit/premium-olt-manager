---
name: multi-olt-management
description: Incluir equipamentos sem misturar catálogos, identidades ou histórico.
---

# multi-olt-management

Reserve um slug estável. Verifique fabricante, driver testado, pin, porta e caminho de secrets. Mantenha desabilitado até concluir validação de leitura. Separe filas e chaves do inventário por OLT. Não herde o legado da AMARO.

## Caso de validação

Dois equipamentos podem ter uma ONU 1/8/1:48 com perfis diferentes. Compare filtros, alarmes e reservas nas duas bases. Um modelo recém-observado não deve propagar um template aprovado para a outra OLT.

Consulte [referências operacionais](references/operacao.md) para os dados históricos e limites aplicáveis. Na raiz do projeto, confira também docs/contract.md e premium/inventory.py.
