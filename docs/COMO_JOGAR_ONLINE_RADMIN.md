# Como jogar o Karting online com um amigo (experimental)

Vale para a **v0.1.1-exp14 em diante**. Não precisa digitar IP: quem hospeda cria uma sala, e ela aparece na lista do amigo.

## Antes de começar (uma vez só)
1. **Os dois:** a mesma versão do port, montada pelo launcher com a **própria** cópia do jogo. Não mande o `LBPKarting.exe` nem a pasta montada.
2. **Os dois:** instalem o Radmin VPN (radmin-vpn.com, grátis) e entrem na **mesma rede** do Radmin. Um cria a rede e passa o nome e a senha ao outro.
3. **Quem cria a sala** precisa do Python que montou o jogo.

## Quem cria a sala
1. Abra o launcher e clique em **ONLINE**.
2. Escreva seu apelido e clique em **Criar sala**. O jogo abre.
3. Se o Windows perguntar pelo Python, marque **redes privadas e públicas** e clique em Permitir. Isso só aparece na primeira vez.
4. No jogo, espere o amigo chegar ao pod. Depois vá ao **computador do pod > Community > Quick Play**.

### Pista (opcional)
- Em **Criar sala**, escolha a **Pista** antes de criar. Sem escolher, ela é sorteada.
- Vale para a primeira corrida. As seguintes saem da votação no fim de cada corrida.

### Karts do computador (opcional)
- Em **Criar sala**, escolha quantos **Karts do computador** entram, de 1 a 6. Só quem cria a sala escolhe, e a lista volta a **Nenhum** toda vez.
- A corrida fecha **30 segundos depois do primeiro kart a chegar**, mesmo se for do computador. Quem não chegou até lá aparece como DNF.
- Está em teste: vimos uma corrida inteira, com o mesmo resultado nas duas telas. A segunda corrida seguida largou e correu, mas o resultado dela ainda não foi visto.

## Quem entra
1. Espere o amigo criar a sala. Abra o launcher e clique em **ONLINE**.
2. Escreva um apelido **diferente** do dele.
3. A sala aparece na lista em poucos segundos. Clique nela e em **Entrar na sala**. O jogo abre.
4. No jogo: **computador do pod > Community > Quick Play**, junto com o amigo.

## O que vocês devem ver
- Os dois na mesma sala. A corrida larga 15 segundos depois que os dois estiverem prontos.
- Um vê o kart do outro andar, e o resultado mostra a mesma ordem e os mesmos tempos nas duas telas.
- Depois do resultado, a sala larga outra pista sozinha.

## Na lista de salas
| Situação | O que quer dizer |
|---|---|
| Abrindo | A sala existe, mas ninguém entrou no Quick Play ainda. Pode entrar. |
| Aberta | Tem gente esperando. Pode entrar. |
| Já largou | A corrida começou. Espere ela acabar: a situação muda sozinha. |
| Cheia | Já tem 8 jogadores. |
| Outra versão: atualizem | As versões não funcionam juntas. Atualizem os dois para a mesma. |

## Se der errado
- **A sala não aparece:** confiram se os dois estão verdes na mesma rede do Radmin. O jogo de quem criou a sala precisa estar aberto, com o Python permitido no firewall.
- **Ainda não aparece:** use **Entrar por IP**, na mesma janela, com o IP `26.x` que o Radmin mostra no PC de quem criou a sala.
- **O Quick Play não acha a sala:** quem entrou fecha o jogo e entra de novo pelo ONLINE. O botão **JOGAR** abre o jogo sem a sala.
- **Trava ou cai:** mandem estes arquivos dos dois PCs, com a hora do problema e uma foto da tela: `user\logs\last_run.log` e, de quem criou a sala, `online_servidor.log`.
  Eles têm apelidos e IPs: mandem só para quem vai ajudar.

Portas, opções e detalhes: `docs/ONLINE_DETALHES.md`, no repositório.
