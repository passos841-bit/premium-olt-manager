# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 17. EXEMPLOS REAIS PARA TESTES

HGU A:

- Interface: 1/8/1:48.
- Serial: INVP0000A002.
- Tipo: HGU-MITRA/ASKY.
- VLAN: 10.
- Upload: SMARTOLT-1G-UP.
- Download: SMARTOLT-1G-DOWN.
- Estado observado: working.
- OLT Rx: -20.557 dBm.
- ONU Tx: 2.609 dBm.
- OLT Tx: 6.664 dBm.
- ONU Rx: -17.774 dBm.
- Atenuação upstream: 23.166 dB.
- Atenuação downstream: 24.438 dB.

HGU B:

- Interface: 1/8/1:52.
- Serial: MSTC0000A003.
- Tipo: HGU-MITRA/ASKY.
- VLAN: 10.
- Upload: SMARTOLT-1G-UP.
- Download: SMARTOLT-1G-DOWN.
- Estado observado: working.
- OLT Rx: -24.430 dBm.
- ONU Tx: 1.917 dBm.
- OLT Tx: 6.660 dBm.
- ONU Rx: -18.478 dBm.
- Atenuação upstream: 26.347 dB.
- Atenuação downstream: 25.138 dB.

Essas duas ONUs já estão autorizadas.

Nunca tentar cadastrar novamente esses seriais.

Utilizar como referências para validar os parsers e templates.

## 31. TESTES AUTOMATIZADOS

Criar testes unitários, integração e testes de interface.

Testar:

- Parsers ZTE.
- Autenticação.
- Modelos.
- Perfis.
- VLANs.
- Importação.
- Estado GPON.
- Potência óptica.
- Respostas incompletas.
- Paginação.
- Timeout.
- Reconexão.
- Duplicidade de serial.
- Duplicidade de ONU ID.
- Simulação de provisionamento.
- Bloqueio de comandos mutáveis.
- Controle de acesso.
- Falhas de banco de dados.
- Falhas de comunicação.
- Recuperação dos serviços.

Utilizar Playwright para testar a interface real.

Utilizar equipamentos simulados para testar alterações.

Não realizar testes destrutivos em produção.

## 34. CRITÉRIOS DE ACEITAÇÃO

O sistema somente poderá ser considerado concluído quando:

- Estiver instalado e funcionando.
- Possuir interface web acessível de forma segura.
- Importar os clientes reais da OLT.
- Identificar novas ONUs pendentes.
- Exibir modelos e perfis existentes.
- Exibir estados operacionais.
- Exibir informações ópticas.
- Possuir banco de dados persistente.
- Possuir autenticação.
- Possuir controle de acesso.
- Possuir auditoria.
- Possuir simulador de provisionamento.
- Possuir testes automatizados.
- Possuir backups verificáveis.
- Possuir documentação.
- Possuir inicialização automática.
- Funcionar sem SmartOLT.
- Funcionar sem depender do Codex.
- Preservar todos os clientes existentes.

Não declarar funcionalidades concluídas sem apresentar evidências reais.
