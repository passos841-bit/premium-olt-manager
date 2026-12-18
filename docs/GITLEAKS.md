# Gitleaks usado na auditoria

A auditoria de publicação (`scripts/auditar-publicacao`) usa o Gitleaks para procurar segredos no histórico
completo e nos arquivos versionados.

| Item | Valor |
|---|---|
| Versão | 8.30.1 (`linux_x64`) |
| Origem | https://github.com/gitleaks/gitleaks/releases |
| SHA-256 do binário `gitleaks` | `88f91962aa2f93ac6ab281d553b9e125f5197bbbce38f9f2437f7299c32e5509` |

## Como a instalação foi verificada

O pacote `gitleaks_8.30.1_linux_x64.tar.gz` foi baixado da página oficial de releases e conferido contra o arquivo de
checksums publicado na própria release (`gitleaks_8.30.1_checksums.txt`) antes de extrair o binário. O pacote foi
removido depois da extração. O SHA-256 acima é do **binário extraído**: ele detecta alteração posterior, mas não
substitui a conferência com a release oficial.

## Verificar a integridade do binário

```bash
# 1. a versão deve ser a documentada
/caminho/do/gitleaks version            # esperado: 8.30.1

# 2. o hash deve ser o da tabela
echo "88f91962aa2f93ac6ab281d553b9e125f5197bbbce38f9f2437f7299c32e5509  /caminho/do/gitleaks" | sha256sum -c -
# esperado: /caminho/do/gitleaks: OK
```

Se o hash não conferir, não use o binário na auditoria: baixe de novo o pacote da release oficial, confira-o contra o
arquivo de checksums da própria release, extraia e registre aqui o novo hash junto com a versão.

## Teste de funcionamento

Um scanner que sempre responde "sem achados" não prova nada. Antes de confiar nele, use um controle positivo: uma
pasta temporária com uma chave de exemplo falsa deve fazer o Gitleaks terminar com código 1, e o projeto limpo deve
terminar com código 0.

```bash
GITLEAKS=/caminho/do/gitleaks scripts/auditar-publicacao
```

## Atualização

Ao trocar de versão, atualize a tabela acima (versão e SHA-256) no mesmo commit em que a nova versão passar a ser
usada, e rode a auditoria completa antes de publicar.
