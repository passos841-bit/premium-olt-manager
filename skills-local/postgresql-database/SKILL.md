---
name: postgresql-database
description: Alterar migrações, validar integridade e recuperar snapshots GPON.
---

# postgresql-database

Acrescente um arquivo SQL numerado sem reescrever migrações aplicadas. Verifique o checksum, restrições por equipamento e transação em PostgreSQL e no modo local. Coordene concorrência na transação, além de qualquer trava no processo.

## Caso de validação

Importe duas vezes a mesma coleta. Interrompa o terceiro lote antes do commit. Os dados anteriores devem permanecer consultáveis. Dispute o mesmo ID de ONU com duas conexões e confirme uma reserva válida.

Consulte [referências operacionais](references/operacao.md) para os dados históricos e limites aplicáveis. Na raiz do projeto, confira também premium/db.py, premium/migrations/ e https://www.postgresql.org/docs/current/backup.html.
