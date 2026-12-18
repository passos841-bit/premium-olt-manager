## Modo operacional (vigente desde 16/12/2026)

Substitui o que abaixo trata de alvo único, janela temporária e liberação pelo servidor. A escrita existe para as OLTs em `PREMIUM_WRITE_OLTS`. Cada operação exige conta de administrador, conferência por leitura, serial e senha (backup individual só no reprovisionamento e na velocidade; excluir, renomear e reiniciar não geram backup); vale para um único equipamento e uma lista fechada de comandos. Resposta não esperada interrompe. Sem `write`, sem terminal livre, sem lote. `READ_ONLY=true` desliga a escrita.

# Segurança da operação

## Regras efetivas

READ_ONLY=true é obrigatório na abertura do serviço. Um valor falso impede a inicialização. O executor só aceita correspondência integral com as leituras em premium/zte/driver.py. Não existe rota de shell, restauração de OLT ou execução de prévia. Os controles valem no backend e no terminal. Nenhuma aprovação do ambiente substitui a autorização interna.

OpenSSH é invocado com parâmetros separados, arquivo de configuração global ignorado, known_hosts com uma única chave previamente conferida, StrictHostKeyChecking=yes, senha, ConnectTimeout por OLT, keepalive 15 s e três tentativas de keepalive. O suporte adicional a ssh-rsa e aes128-cbc é condicionado ao cadastro legacy. Uma chave divergente impede acesso. O terminal do equipamento, respostas integrais e credenciais não são enviados à auditoria. Apenas mensagens categorizadas e dados extraídos entram no banco.

O acesso local aos arquivos secretos é controlado por permissões de volume. O material de autenticação precisa ser legível pelo coletor, fica em arquivos 0600 em diretório 0700 e não é cifrado pela aplicação. Proteger o disco e o acesso root da VPS. O painel monta credenciais em leitura, o serviço de backup e o MCP não montam as credenciais dos equipamentos. Não incluir esses volumes em snapshots compartilhados. O formato do banco de inventário contém dados pessoais. Aplicar acesso mínimo e política de retenção do provedor.

A autenticação de painel usa scrypt N=131072, r=8, p=1, sal aleatório e comparação em tempo constante. Há no máximo duas operações de hash simultâneas por processo. Cinco falhas por conta ou 25 por endereço em 15 minutos bloqueiam tentativas até expiração. Em túnel o IP pode ser compartilhado. A sessão usa token aleatório com digest no banco, janela de inatividade de 30 minutos e limite absoluto de 8 horas. O token CSRF vincula as ações à sessão e a origem é conferida. O navegador apaga a sessão por inatividade de interação. Desativar a conta revoga sessões e o último admin fica protegido. Ver recomendações [OWASP de senhas](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) e [sessões](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

| Função | Privilégios |
|---|---|
| viewer | Consultar inventário, estados, catálogos, histórico e IDs livres |
| operator | Leituras, solicitar coleta dentro do intervalo e simular no sistema local |
| admin | Permissões anteriores, usuários, cadastros locais, auditoria e listagem de backups |

Não informar comandos arbitrários, chaves privadas ou senhas por chat, logs, histórico de shell e Git. No navegador, somente as senhas de contas da aplicação são enviadas via HTTPS. O serviço desativa os logs de acesso HTTP. Não armazenar gravações de terminal do momento de entrada das credenciais. Falhas de autenticação requerem conferência local, sem tentativas manuais repetidas.

## Proposta de firewall da VPS, ainda sem aprovação

A informação anterior do operador indicava INPUT, FORWARD e OUTPUT permissivos e UFW inativo. O isolamento desta execução impediu confirmar o estado do host. Nenhuma regra foi aplicada.

1. Inventariar listeners TCP e UDP, serviços PM2, IPv4 e IPv6, portas administrativas reais, redes de origem e dependências. Salvar as regras existentes de modo privado. Preparar console de recuperação, segunda sessão SSH funcional e reversão temporizada antes de qualquer mudança.
2. Preservar loopback, fluxos estabelecidos e relacionados, ICMP essencial e ICMPv6 quando aplicável. Preservar SSH administrativo na porta existente, preferencialmente de origens de gestão confirmadas. Preservar UDP 51820 de WireGuard. Confirmar se a origem do peer é estática antes de qualquer restrição por IP.
3. Preservar todas as portas de operação identificadas e seus fluxos de retorno. Após revisão das exceções, propor negação padrão de novas entradas não autorizadas. Não bloquear tráfego de saída ou encaminhamento em uso. Revisar em conjunto o efeito das pontes Docker, incluindo a saída autorizada à OLT e preservação de wg-amaro. Não alterar NAT, firewall ou rotas do MikroTik, SmartOLT-VPN, BGP, failover ou PPPoE.
4. PostgreSQL sem publicação, sem Redis e MCP somente stdio. O painel deve permanecer restrito ao loopback e túnel. Validar mapeamentos de publicação e cadeias Docker além do UFW, conforme a [documentação do Docker](https://docs.docker.com/engine/install/ubuntu/).
5. Solicitar aprovação explícita do responsável para um conjunto concreto de regras e janela de implantação. Validar nova sessão administrativa, funcionamento da VPN e serviços existentes antes de cancelar a reversão. Não reiniciar a VPS.

## Preparação para futuras alterações

Não habilitar provisionamento com uma variável ou botão. Uma futura versão exigirá liberação administrativa distinta, aprovação individual de plano imutável, consulta atual de pendência e IDs, resposta confirmada por comando e conferência de configuração, estado e óptica. Falhas parciais exigem reconciliação manual. Nunca excluir uma ONU por conta própria, repetir escrita após interrupção ou enviar write para testar persistência.

## Autorização de ONUs (Fase 17)

READ_ONLY=true continua obrigatório. Não há canal de escrita para equipamento real: o executor aceita somente o simulador, e o terminal SSH mantém apenas leituras. Detalhes e proposta de liberação em PROVISIONAMENTO.md.

| Ação | Função mínima |
|---|---|
| Buscar pendências, preparar e cancelar a própria prévia, verificar por leitura | operator |
| Confirmar, executar no simulador, encerrar pendência, registrar conferência de internet | admin |

A confirmação exige serial digitado, hash da prévia e a senha do painel. Tentativas erradas usam o mesmo limite do login (5 em 15 minutos), portanto também bloqueiam novos logins dessa conta. A senha não é armazenada nem vai para a auditoria. Confirmar uma operação e "Buscar agora" abrem uma sessão SSH de leitura na OLT, nunca ao mesmo tempo que uma coleta. A auditoria de cada operação grava quem, quando, passo e resultado; os comandos aparecem pelo número e verbo.

### Uma sessão por OLT (Fase 18)

No painel, coleta, busca e confirmação se excluem (a segunda é recusada com "aguarde"). Entre processos do mesmo container, o driver mantém uma trava de arquivo por equipamento em /tmp: o segundo processo espera até 300 s e então desiste sem conectar. A trava não alcança o SmartOLT nem acessos manuais à OLT.

## Reprovisionamento individual (Fase 20)

Admin apenas. Lista fechada de comandos por etapa; `no onu` só com o ID aprovado e só na primeira etapa. Liberação temporária criada no servidor, presa a serial, porta, ID e hash dos comandos, consumida no início da execução. O backup fica no banco do painel (entra nos backups) e só contém linhas de template, portanto sem senhas de PPPoE ou Wi-Fi: uma ONU com essas linhas é recusada. READ_ONLY=true não é alterado por nada deste fluxo.

## Canal de escrita (Fase 21)

Passa a existir código capaz de configurar a OLT. Ele está no contêiner, fechado por `READ_ONLY=true`: `enabled()` só aceita o valor `false`, e a aplicação não inicia com ele. Quem tiver acesso root ao servidor e alterar o código ou o ambiente pode abri-lo; a proteção contra isso é o próprio controle de acesso ao servidor. A instrução do CLAUDE.md sobre o executor continua valendo para `driver.py`; revisar o texto é decisão do administrador.

## Revisão operacional (Fase 22)

- Segunda trava: `PREMIUM_WRITE_TARGET=serial,porta,id`. Sem ela, ou com outro equipamento, o canal não abre.
- Liberação: uma por vez nos dois fluxos, 10 minutos, um uso, presa a operação, serial, porta, ID e hash; cancelada junto com a operação. Criação, recusa de serial e consumo ficam nos eventos; a expiração não gera evento próprio.
- Prazo da prévia e da confirmação: 10 minutos cada. Recuperação confirmada e não executada volta a `partial`.
- Limites da auditoria: a liberação pela linha de comando é registrada como `cli`, sem identidade individual; o mesmo administrador pode preparar e confirmar.
- Resposta inesperada da OLT é guardada (até 120 caracteres) no evento. Os comandos não carregam senhas.
- `premium fingerprint` grava apenas hashes; nenhum texto de configuração.

## Habilitação controlada (Fase 23)

Substitui a descrição de trava das fases 21 e 22. Alvo fixo em `premium/writegate.py`; ambiente só confirma e define prazo (até 4 h). Camadas independentes: subida do painel, criação da liberação, início da execução, abertura do canal, cada envio (alvo e prazo) e contexto de cada comando (porta e ONU). Somente o serviço `panel` pode receber `READ_ONLY=false` no compose; backup, prepare e mcp são fixos em `true`.

**Limites.** Root no servidor pode alterar código e ambiente. As travas garantem o que o painel envia, não o que a OLT faz. Terminal e SmartOLT continuam fora do controle do painel.

## Acesso externo (16/12/2026)

`https://olt.quicks.cc` chega pelo Nginx da VPS, que só aceita endereços da Cloudflare; a porta 8443 continua só em 127.0.0.1. Hosts em `premium/web.py`, sem curinga. Sessão, CSRF, origem e cookie `__Host-` inalterados. O limite de tentativas usa `CF-Connecting-IP` somente para o Host público: se o Nginx deixar de restringir à Cloudflare, esse cabeçalho passa a ser falsificável. Exposto à internet, o limite por conta (5 erros em 15 min) permite a um estranho que saiba o nome de usuário bloquear essa conta temporariamente, inclusive no túnel local. Proteção adicional recomendada: Cloudflare Access ou restrição por IP.

## Identidade da OLT fora do código (18/12/2026)

Host, porta, usuário SSH e impressão digital ficam em configuração local (`premium/site.py`), nunca no Git. A âncora contra alteração pelo painel continua: a OLT `amaro` não aceita mudança desses campos pela API, e o vínculo no volume de segredos (somente leitura no painel) precisa coincidir. O driver continua exigindo `StrictHostKeyChecking=yes` com a chave fixada cujo SHA256 seja a impressão digital cadastrada. Arquivo de configuração gravável por grupo/outros é recusado.
