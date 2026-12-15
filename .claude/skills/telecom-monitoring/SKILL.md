---
name: telecom-monitoring
description: Investigar alarmes, estado GPON e degradação de potência óptica.
---

# telecom-monitoring

Compare leituras da mesma ONU e direção em instantes distintos. Verifique a idade do dado óptico separadamente da idade do estado. Adote limites revisados para a classe cadastrada. Diferencie perda de coleta, energia, sinal e serviço IP.

## Caso de validação

Na referência B, OLT Tx 6,660 menos ONU Rx −18,478 resulta em 25,138 dB. Compare a potência recebida com o limiar, nunca a atenuação com dBm. Um estado working não comprova PPPoE.

Consulte [referências operacionais](references/operacao.md) para os dados históricos e limites aplicáveis. Na raiz do projeto, confira também INVENTARIO-OLT.md e premium/inventory.py.
