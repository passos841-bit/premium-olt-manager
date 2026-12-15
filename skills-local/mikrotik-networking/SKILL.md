---
name: mikrotik-networking
description: Diagnosticar o caminho autorizado entre VPS, WireGuard e AMARO.
---

# mikrotik-networking

Confira a interface e a rota /32 com ip route get 192.0.2.10. Compare o horário do handshake com tráfego recente e diferencie indisponibilidade real de namespace isolado. Nunca imprima o arquivo de configuração. Restrinja o diagnóstico ativo ao ICMP e SSH previamente autorizados.

## Caso de validação

Se o ambiente só mostrar lo, registre acesso inconclusivo. Ao confirmar a rota no host, espere wg-amaro. Preserve a origem NAT observada, o segundo túnel e a configuração RouterOS.

Consulte [referências operacionais](references/operacao.md) para os dados históricos e limites aplicáveis. Na raiz do projeto, confira também INVENTARIO-OLT.md e https://help.mikrotik.com/docs/.
