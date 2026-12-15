# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 23. IMPORTAÇÃO AUTOMÁTICA

Implementar sincronização capaz de importar:

- OLTs.
- Placas.
- Portas.
- Modelos.
- ONUs autorizadas.
- Perfis de velocidade.
- VLANs.
- Configuração individual.
- Padrões OMCI.
- Estados operacionais.
- Informações ópticas.

A importação deve ser somente leitura.

Não cadastrar novamente equipamentos existentes.

Evitar duplicidades.

Detectar consultas incompletas.

Não excluir registros do banco quando houver falha de comunicação.

Utilizar processamento incremental e limitar a frequência de consultas para evitar sobrecarga da OLT.

Separar estados atuais, últimos estados conhecidos e estados desconhecidos.

## 30. BACKUPS

Implementar:

- Backup do PostgreSQL.
- Backup das configurações da aplicação.
- Backup dos templates.
- Exportação do inventário.
- Rotação de backups.
- Verificação de integridade.
- Procedimento de restauração.
- Documentação de recuperação.

Não executar automaticamente comandos write ou alterações na OLT para produzir backups.
