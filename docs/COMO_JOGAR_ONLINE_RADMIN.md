# Como jogar o online do Karting pelo Radmin VPN (experimental)

Guia curto para duas pessoas correrem juntas, cada uma no seu PC. O servidor é o nosso (`net/server`) e roda no PC de
quem hospeda. Nada passa por servidor da Sony nem por servidor de fora: só pela rede do Radmin (IPs `26.x.x.x`).

**Estado:** com dois jogos no mesmo PC, a corrida vai do começo ao fim: cada um vê o kart do outro, os dois pegam itens, a tela de resultado mostra a
mesma ordem, e a sala larga outra corrida sozinha. **Entre dois PCs ainda não foi testado.** Conferido com as **v0.1.1-exp9 e exp10**, que já levam tudo o que
este guia usa. **Usem a mesma versão nos dois PCs**: ela aparece no launcher.

## 1. O que cada um precisa

| | Quem hospeda | Amigo |
|---|---|---|
| Radmin VPN (radmin-vpn.com, grátis) | sim | sim |
| O port do Karting, montado pelo launcher com a própria cópia do jogo | sim | sim |
| A mesma versão do port | sim | sim |
| Python 3.11 ou mais novo (o mesmo que montou o jogo; python.org, marcar **"Add python.exe to PATH"**) | sim, e no PATH | só para montar |

> **Não mande o `LBPKarting.exe` nem a pasta montada para o amigo:** eles têm código gerado do seu jogo. O amigo baixa o mesmo
> pacote e monta com a própria cópia do jogo.

## 2. Radmin (uma vez)

1. Os dois instalam e abrem o Radmin VPN.
2. Quem hospeda: **Rede → Criar rede** (nome e senha). O amigo: **Rede → Entrar numa rede existente**, com o mesmo nome e
   a mesma senha.
3. Cada um vê o próprio IP `26.x.x.x` no topo da janela do Radmin. **O amigo precisa do IP de quem hospeda.**

## 3. Quem hospeda

1. No launcher, abra **Configurações → Online**:
   - **Apelido:** 3 a 16 letras, números, `_` ou `-`;
   - marque **Hospedar neste PC**;
   - o botão **Meu IP** mostra o seu `26.x`, que você passa ao amigo.
2. Salve e clique em **JOGAR**. (Dá para mudar o mesmo dentro do jogo, em **F3 → Online**, mas aí é preciso fechar e abrir de novo.)
3. Ao abrir, o jogo sobe sozinho o servidor e o DNS no IP Radmin deste PC. Não abre janela, e os dois fecham junto com o
   jogo. Os registros ficam em `online_servidor.log` e `online_dns.log`, na pasta do port.
   - Sem Radmin ligado, o servidor sobe só neste PC (`127.0.0.1`) e o amigo não consegue entrar.
4. **Firewall do Windows:** na primeira vez, o Windows pergunta se o Python pode usar a rede. Marque **Redes públicas**,
   porque o Radmin é uma rede pública para o Windows, e permita.

**Portas** (só no IP 26.x de quem hospeda; o roteador não precisa de nada, o Radmin cuida disso):

| Porta | Uso |
|---|---|
| TCP 10050 | PlayerConnect (login) |
| TCP 10501, 10505, 10510 | bombd: diretório, gamemanager, matchmaking |
| UDP 50002 | gameserver (a corrida) |
| UDP 53 | DNS do jogo |

### Checklist de quem hospeda (antes de chamar os amigos)

- [ ] Radmin aberto e verde, na rede criada; anote o seu IP `26.x` e passe aos amigos.
- [ ] `python --version` no Prompt de Comando responde 3.x.
- [ ] Launcher → Online: apelido preenchido e **Hospedar neste PC** marcado antes de abrir o jogo.
- [ ] `python kit\checar_online.py`, na pasta do port, termina em `PRONTO`.
- [ ] Os dois launchers mostram a mesma versão.
- [ ] Na primeira abertura, o Windows perguntou pelo Python e você liberou **redes públicas**.
- [ ] O `online_servidor.log` (ao lado do `port_settings.ini`) tem a linha `no ar: PlayerConnect http://26.x...:10050`.
- [ ] Nenhum outro servidor aberto (um segundo jogo com Hospedar=Sim, ou o servidor à mão): as portas ficam ocupadas.
- [ ] Teste do amigo: no PC dele, `ping 26.x.x.x` de quem hospeda responde.
- [ ] Todos entram no Quick Play **antes de acabar a contagem** de 15 s. Depois da largada a sala fecha para quem chega:
  ela só reabre quando todos saírem.

## 4. Amigo

1. Espere quem hospeda abrir o jogo.
2. No launcher, **Configurações → Online**:
   - **Apelido:** precisa ser diferente do apelido de quem hospeda;
   - **IP do amigo:** o IP `26.x` de quem hospeda;
   - **Hospedar neste PC:** desmarcado.
3. Salve e clique em **JOGAR**.

### Versões diferentes
Até a v0.1.1-exp10, o port **não avisa** quando os dois têm versões diferentes: confiram no launcher. **Depois dela**, o launcher de quem entra
pergunta ao PC de quem hospeda e escreve na tela:
- **"Dá para jogar assim":** as versões são diferentes, mas o online é o mesmo. O jogo abre normalmente.
- **"Elas não funcionam juntas no online":** o launcher pergunta se você quer jogar mesmo assim. O certo é atualizar os dois.
- **"Seu amigo ainda não abriu a partida, ou o IP dele está errado":** peça para ele abrir o jogo primeiro.

Quem hospeda também vê, no launcher, o apelido e a versão de quem entrou com outra.

## 5. Na partida (os dois)

1. No pod, vá ao **computador** → **Community** (para baixo) → **Quick Play**.
2. Os dois caem na mesma sala. A corrida começa quando os dois estão prontos: são 15 s de contagem, depois a largada.
3. A pista é sorteada por sala entre as pistas de corrida de versus do jogo.

**Opções** (no `port_settings.ini`, seção `[online]`):
- `jogadores=2`: quantos humanos prontos a sala espera (1 a 8);
- `pasta=`: onde estão o `net\server` e o `tools\online_dns_local.py`. O jogo procura cada um separadamente em `pasta=`,
  na pasta do `.exe` e na de cima. No pacote os dois já vêm no lugar certo: deixe vazio;
- para fixar uma pista, quem hospeda põe `LBPK_PISTA=612` no ambiente (612 = Garden Grip).

## 6. Quem sai, cai ou volta

- **Saiu pelo menu ou fechou o jogo:**
  - o servidor tira o jogador da sala: na hora com `leaveCurrentGame`/RESET, ou em **25 s sem sinal** numa queda;
  - os outros recebem a saída (`PlayerLeave` e `playerLeft`), e os objetos dele somem;
  - na contagem, o grid é refeito.
- **Voltou** (abriu o jogo de novo e entrou no Quick Play): a conexão velha com o mesmo nick é derrubada e a nova fica.
  Só funciona antes da largada.
- **3 ou 4 jogadores:**
  - a sala começa com `jogadores=` prontos (padrão 2), e quem chega durante a contagem entra no grid;
  - quem não responde num passo da largada é esperado no máximo **60 s** (`LBPK_ESPERA_MAX_S`); depois a sala segue
    sem ele.
- **A sala fecha sozinha** quando o último sai; a próxima entrada abre uma sala nova, com pista nova.
- **Quem hospeda fechou e reabriu o jogo** (o servidor reinicia junto):
  - o login de cada um fica em `net\server\lbpk_server\dados\sessoes.json` e volta com o servidor: o amigo segue
    reconhecido, com o mesmo nick e número de jogador;
  - a sala e a corrida em curso se perdem: todos voltam ao pod e entram de novo no Quick Play;
  - um login parado há mais de 24 h é esquecido.
- **Fim de corrida:** quando o primeiro cruza a linha, os outros têm 30 s para chegar; quem não chega sai como DNF. O resultado fica
  45 s na tela, com a votação da próxima pista, e a sala larga de novo sozinha.

## 7. Se a internet estiver ruim

- **Pegar item demora um pouco:** o jogo pede o item ao PC de quem hospeda e espera a resposta. Com `ping` de 160 ms, são cerca de 0,2 s.
- **Alguém ficou preso ao entrar na sala:** saia e entre de novo. Até a v0.1.1-exp10 isso pode acontecer se um pacote se perder bem na hora; o conserto entra depois dela.
- **Melhora:** cabo no lugar do Wi-Fi, e fechar downloads e vídeos nos dois PCs. Quem tem a melhor internet hospeda.
- **Quanto é ruim?** `ping 26.x.x.x` por um minuto (`ping -n 60`) mostra o tempo e a perda. Testamos sem o segundo PC, com cópias falsas do jogo, até 300 ms de ping e 5% de perda, e a corrida foi até o fim.

## 8. Se não entrar

- **O Quick Play não acha nada ou dá erro de conexão:** confira o IP e a hospedagem no launcher; se mudou no F3, reabra o jogo. A janela de texto
  do jogo (stderr) mostra `[online] port_settings: servidor=...` ou `[online] hospedar: ...` logo na abertura.
- **Amigo não conecta:**
  - o Radmin dos dois precisa estar verde na mesma rede;
  - o IP digitado é o 26.x de **quem hospeda**;
  - o firewall de quem hospeda precisa liberar o Python em rede pública;
  - teste com `ping 26.x.x.x` no PC do amigo.
- **Quem hospeda não sobe o servidor:** o `online_servidor.log` diz o motivo. O mais comum é o Python fora do PATH ou a
  porta já em uso por outro servidor aberto.
- **Para testar, sem o F3:**
  - servidor à mão: `python net\server\lbpk_server\servidor_karting.py --escutar <26.x> --rede-radmin --eula-aceita`;
  - DNS: `python tools\online_dns_local.py --ip <26.x> --escutar <26.x> --rede-radmin`.
