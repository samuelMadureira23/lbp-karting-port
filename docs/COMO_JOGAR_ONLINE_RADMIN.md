# Como jogar o Karting online com um amigo (experimental)

Não precisa digitar IP: quem hospeda cria uma sala, e ela aparece na lista do amigo.

- **Jogar juntos no pod:** a partir da **v0.1.1-exp16**. Os dois ficam no mesmo pod e quem criou escolhe a fase no computador.
- **Quick Play:** a partir da **v0.1.1-exp14**. A sala corre pistas de Versus, uma atrás da outra.

## Antes de começar (uma vez só)
1. **Os dois:** a mesma versão do port, montada pelo launcher com a **própria** cópia do jogo. Não mande o `LBPKarting.exe` nem a pasta montada.
2. **Os dois:** instalem o Radmin VPN (radmin-vpn.com, grátis) e entrem na **mesma rede** do Radmin. Um cria a rede e passa o nome e a senha ao outro.
3. **Quem cria a sala** precisa do Python que montou o jogo.

## Jogar juntos no pod
**Quem cria:**
1. Abra o launcher, clique em **ONLINE**, escreva seu apelido e clique em **Criar sala**. O jogo abre.
2. Se o Windows perguntar pelo Python, marque **redes privadas e públicas** e clique em Permitir. Isso só aparece na primeira vez.
3. Espere no pod. O amigo aparece ao seu lado. Depois que o pod dele carrega, pode levar até meio minuto.
4. Vá ao **computador do pod > Story**, escolha a fase e aperte **Play**. Os dois vão para ela.

**Quem entra:**
1. Espere o amigo criar a sala. Abra o launcher, clique em **ONLINE** e escreva um apelido **diferente** do dele.
2. Clique na sala da lista e em **Entrar na sala**. O jogo abre no seu pod e depois leva você ao dele: pode levar até meio minuto. Tanto faz quem chega primeiro ao pod.
3. Espere: quem escolhe a fase é o dono da sala.

**Bom saber:**
- Quem nunca jogou começa pelo tutorial. Termine-o antes: o pod só abre depois dele.
- Antes da largada há uma conversa da história. A corrida começa quando os dois passarem por ela.
- Visto até agora em um PC só, com dois jogos: o encontro no pod, corridas e uma batalha inteiras com karts do computador, a volta ao pod e outra fase em seguida. Também com atraso e perda de internet simulados. Em dois PCs ainda não.
- A sala espera o amigo por **10 minutos**. Se ele demorar mais, feche o jogo e crie outra.
- Se alguém sair da cadeira durante a conversa, a corrida espera. Para seguir sem essa pessoa, ela precisa fechar o jogo.
- Depois da corrida, espere quem criou a sala escolher **Return to Pod**: você volta junto. Se você escolher antes, o jogo avisa que você vai sair do grupo. Pode confirmar: você volta ao grupo sozinho quando quem criou a sala também voltar ao pod.
- **Replay** repete a fase com os dois. Quem escolhe é quem criou a sala, e é o PC dele que precisa desta versão ou de uma mais nova. Nas anteriores, o Replay trava os dois jogos.
- **O que fica gravado:** cada jogo grava o seu. A fase vencida só conta para quem já tinha aberto essa fase no próprio jogo. Quem ainda não chegou nela corre normalmente, mas a fase continua fechada quando jogar sozinho.
- Antes de abrir pelo ONLINE, o launcher copia o seu save e guarda as 5 últimas cópias, em `user\backups\online`.
- Se o jogo do seu amigo fechar, ele abre de novo pelo ONLINE e entra outra vez no grupo. No meio de uma corrida, ele só consegue entrar quando quem criou a sala voltar ao pod.
- Se quem criou a sala fechar o jogo, os dois fecham e criam outra.

## Quick Play (segunda opção)
**Quem cria:** em **ONLINE**, abra **Outras opções** e clique em **Criar sala Quick Play**. **Quem entra:** pela lista, como acima.
No jogo, os dois vão ao **computador do pod > Community > Quick Play**.

### Pista (opcional)
- Em **Outras opções**, escolha a **Pista** antes de criar. Sem escolher, ela é sorteada.
- Vale para a primeira corrida. As seguintes saem da votação no fim de cada corrida.

### Karts do computador (opcional)
- Em **Outras opções**, escolha quantos **Karts do computador** entram, de 1 a 6. Só quem cria a sala escolhe, e a lista volta a **Nenhum** toda vez.
- A corrida fecha **30 segundos depois do primeiro kart a chegar**, mesmo se for do computador. Quem não chegou até lá aparece como DNF.
- Está em teste: vimos uma corrida inteira, com o mesmo resultado nas duas telas. A segunda corrida seguida largou e correu, mas o resultado dela ainda não foi visto.

### O que vocês devem ver
- Os dois na mesma sala. A corrida larga 15 segundos depois que os dois estiverem prontos.
- Um vê o kart do outro andar, e o resultado mostra a mesma ordem e os mesmos tempos nas duas telas.
- Depois do resultado, a sala larga outra pista sozinha.

## Na lista de salas
| Situação | O que quer dizer |
|---|---|
| Abrindo | A sala existe, mas ninguém entrou nela ainda. Pode entrar. |
| Aberta | Tem gente esperando. Pode entrar. |
| Já largou | A corrida começou. Espere ela acabar: a situação muda sozinha. |
| Cheia | Já tem 8 jogadores (4, se for de pod). |
| Outra versão: atualizem | As versões não funcionam juntas. Atualizem os dois para a mesma. |
| Seu jogo é antigo | A sala é de pod e o seu jogo ainda não sabe entrar nele. Atualize. |

## Se der errado
- **O amigo não aparece:** deixe o launcher aberto e olhe a tela inicial dele. Depois de um tempo ele diz o motivo provável: tutorial, porta fechada, PC do amigo sem resposta ou Python bloqueado no Firewall. Ele só avisa: não muda nada no Windows.
- **A sala não aparece:** confiram se os dois estão verdes na mesma rede do Radmin. O jogo de quem criou a sala precisa estar aberto, com o Python permitido no firewall.
- **Ainda não aparece:** use **Entrar por IP**, na mesma janela, com o IP `26.x` que o Radmin mostra no PC de quem criou a sala.
- **O amigo não aparece no pod, ou o Quick Play não acha a sala:** quem entrou fecha o jogo e entra de novo pelo ONLINE. O botão **JOGAR** abre o jogo sem a sala.
- **Trava ou cai:** mandem estes arquivos dos dois PCs, com a hora do problema e uma foto da tela: `user\logs\last_run.log` e, de quem criou a sala, `online_servidor.log`.
  Eles têm apelidos e IPs: mandem só para quem vai ajudar.

Portas, opções e detalhes: `docs/ONLINE_DETALHES.md`, no repositório.
