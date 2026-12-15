# Referência do operador • dados históricos, sem confirmação de campo nesta instalação

## 6. OLT DE PRODUÇÃO

- Nome: OLT-ZTE-COND-AMARO.
- Fabricante: ZTE.
- Modelo: C300.
- Hostname CLI: ZXAN.
- Versão registrada na configuração: V4.8.35.
- IP: 192.0.2.10.
- Porta SSH: 22.
- Usuário: usuario-olt.
- Autenticação: senha.
- Modo privilegiado: enable.
- Telnet também habilitado, preservar.
- Aproximadamente 279 ONUs autorizadas.

O acesso SSH já foi validado.

Comando simplificado:

    ssh olt-amaro

Configuração existente:

    /root/.ssh/olt-amaro.conf

Parâmetros:

    Host olt-amaro
        HostName 192.0.2.10
        User zte
        Port 22
        ConnectTimeout 10
        HostKeyAlgorithms +ssh-rsa
        Ciphers +aes128-cbc
        StrictHostKeyChecking yes
        ServerAliveInterval 15
        ServerAliveCountMax 3

A configuração principal do SSH inclui esse arquivo.

A impressão digital RSA registrada é:

    SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA

Preservar a verificação da chave do servidor.

Não habilitar algoritmos legados globalmente.

Solicite as senhas de autenticação e enable através de mecanismo seguro quando necessário.

Não registrar senhas no código, Git, logs, relatórios ou prompts.

## 13. COMANDOS ZTE COMPROVADAMENTE FUNCIONAIS

Consultar placas:

    show card

Consultar modelos:

    show onu-type gpon

Consultar perfis:

    show gpon profile tcont
    show gpon profile traffic

Consultar ONUs aguardando autorização:

    show gpon onu uncfg

Quando não há ONUs pendentes, retorna:

    %Code 62310-GPONSRV : No related information to show.

Interpretar como lista vazia, não como erro.

Consultar inventário de uma porta:

    show gpon onu baseinfo gpon-olt_1/8/1

Consultar estado operacional:

    show gpon onu state gpon-olt_1/8/1

Consultar configuração da porta:

    show running-config interface gpon-olt_1/8/1

Consultar configuração individual:

    show running-config interface gpon-onu_1/8/1:48

Consultar configuração OMCI:

    show onu running config gpon-onu_1/8/1:48

Consultar potência óptica:

    show pon power attenuation gpon-onu_1/8/1:48

Consultar SSH:

    show ssh

Consultar configuração completa:

    show running-config

A configuração completa pode conter informações sensíveis. Sanitizar os dados e evitar armazenamento desnecessário.

O comando show version apresentou ambiguidade. Descobrir a sintaxe correta mediante ajuda da CLI.

Não inventar comandos ZTE. Validar sua compatibilidade antes de utilizar.

## 14. DRIVER SSH

Implementar um driver específico para ZTE C300.

Características obrigatórias:

- Sessão SSH interativa.
- Suporte a ssh-rsa e aes128-cbc exclusivamente para equipamentos legados cadastrados.
- Verificação de chave do servidor.
- Identificação dos prompts ZXAN>, ZXAN# e ZXAN(config)#.
- Autenticação inicial.
- Autenticação enable.
- Tratamento de paginação.
- Tratamento de quebra de linhas.
- Controle de timeout.
- Fila de comandos por equipamento.
- Limitação de concorrência.
- Reconexão para consultas de leitura.
- Sanitização de logs.
- Detecção de respostas incompletas.
- Identificação de erros específicos da ZTE.

A OLT pode encerrar sessões ociosas.

Nunca considerar um comando executado apenas porque foi enviado.

Aguardar a resposta e o prompt correto.

Nunca repetir automaticamente comandos de escrita após timeout ou desconexão.

Validar o estado real antes de decidir qualquer recuperação.
