---
name: gpon-provisioning
description: Simular autorizações VEIP e FLOW por porta sem habilitar escrita.
---

# gpon-provisioning

Cruze a ONU pendente com a configuração das ONUs do mesmo tipo na mesma PON. Ofereça as alternativas e exija seleção do operador. Valide catálogo, par de VLANs, perfis, identificador livre e serial em nova leitura do inventário. Simule falha após cada trecho no laboratório. Nunca envie a prévia ao SSH.

## Caso de validação

Um mesmo HGU-MITRA pode exigir FLOW ou VEIP. Para ONT-1GE valide somente eth_0/1. Rejeite ambas as HGUs históricas, nomes com nova linha e colisões entre operadores. Recuse write mesmo após simulação bem-sucedida.

Consulte [referências operacionais](references/operacao.md) para os dados históricos e limites aplicáveis. Na raiz do projeto, confira também PROVISIONAMENTO.md, PERFIS-GPON.json e tests/.
