# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 19. DESIGN DO PAINEL

Criar um painel profissional de telecomunicações, inspirado nas funcionalidades do SmartOLT, mas com identidade visual própria.

Nome: PREMIUM OLT MANAGER.

Idioma: português do Brasil.

Características:

- Interface moderna.
- Tema escuro e claro.
- Responsividade.
- Menu lateral recolhível.
- Indicadores em tempo real.
- Gráficos interativos.
- Tabelas com pesquisa e filtros.
- Paginação.
- Exportação.
- Layout adequado para monitores de NOC.

Não utilizar dados fictícios como se fossem reais.

Identificar informações desatualizadas e falhas de comunicação.

## 20. MENU PRINCIPAL

Criar:

- Dashboard.
- OLTs.
- Placas.
- Portas GPON.
- ONUs autorizadas.
- ONUs não autorizadas.
- Modelos de ONU.
- Perfis de velocidade.
- VLANs.
- Templates.
- Provisionamento.
- Monitoramento.
- Alarmes.
- Histórico.
- Backups.
- Usuários.
- Auditoria.
- Configurações.

## 21. DASHBOARD

Apresentar:

- Total de OLTs.
- OLTs online.
- OLTs offline.
- Total de ONUs cadastradas.
- ONUs online.
- ONUs offline.
- ONUs em LOS.
- ONUs em DyingGasp.
- ONUs pendentes.
- ONUs com sinal crítico.
- Ocupação das portas GPON.
- Distribuição por modelo.
- Distribuição por VLAN.
- Histórico de disponibilidade.
- Histórico de potência óptica.
- Alarmes recentes.
- Última sincronização.

Os valores devem ser provenientes de consultas reais.

## 22. GERENCIAMENTO DE ONUs

Exibir:

- Nome do cliente.
- Número de série.
- Modelo físico quando identificado.
- Tipo configurado.
- OLT.
- Rack.
- Shelf.
- Slot.
- PON.
- ONU ID.
- VLAN.
- Perfil de upload.
- Perfil de download.
- Estado administrativo.
- Estado operacional.
- Estado OMCC.
- Estado de configuração.
- OLT Rx.
- OLT Tx.
- ONU Rx.
- ONU Tx.
- Atenuação upstream.
- Atenuação downstream.
- Histórico.
- Horário da última atualização.

Permitir filtros por OLT, porta, serial, modelo, VLAN, estado e sinal.

Interpretar corretamente:

- working: ONU operacional na rede GPON.
- LOS: perda de sinal óptico.
- DyingGasp: indicação de perda de alimentação ou desligamento.

Não confundir ONU working com conexão PPPoE ou navegação na internet confirmada.
