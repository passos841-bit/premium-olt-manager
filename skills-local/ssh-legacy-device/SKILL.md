---
name: ssh-legacy-device
description: Verificar host legado e depurar o diálogo interativo sem expor segredos.
---

# ssh-legacy-device

Use ssh -G olt-amaro e compare ssh-keygen -F 192.0.2.10 com o pin. O cadastro deve restringir os algoritmos a uma única sessão. Teste a máquina de estados com fragmentação de prompt, paginação intercalada e desconexão antes da resposta final. Não grave a transcrição.

## Caso de validação

Se aparecer ZXAN(config)# durante uma leitura, interrompa a sessão. Uma divergência na chave é falha definitiva. Só uma leitura permitida pode ser reenviada após reconexão.

Consulte [referências operacionais](references/operacao.md) para os dados históricos e limites aplicáveis. Na raiz do projeto, confira também premium/zte/ e https://man.openbsd.org/ssh_config.
