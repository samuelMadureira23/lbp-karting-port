# Como jogar o online do Karting pelo Radmin VPN (experimental)

Guia curto para duas pessoas correrem juntas, cada uma no seu PC. O servidor é o nosso (`net/server`) e roda no PC de
quem hospeda. Nada passa por servidor da Sony nem por servidor de fora: só pela rede do Radmin (IPs `26.x.x.x`).

**Estado:** dois jogos no mesmo PC já correm juntos pelo IP Radmin (sala, contagem, largada e corrida). Ainda falta: ver os karts um do outro andando na pista (sincronia de posição) e o fim da
corrida (resultado, votação da próxima pista). Entre dois PCs ainda não foi testado.

## 1. O que cada um precisa

| | Quem hospeda | Amigo |
|---|---|---|
| Radmin VPN (radmin-vpn.com, grátis) | sim | sim |
| O port do Karting (`LBPKarting.exe` + pasta do jogo) | sim | sim |
| Python 3 (python.org, marcar **"Add python.exe to PATH"**) | sim | não |
| A pasta do port inteira (`net\server` e `tools\online_dns_local.py` ao lado do build) | sim | não |

> **Não mande o `LBPKarting.exe` nem a pasta montada para o amigo:** eles têm código gerado do seu jogo. O amigo baixa o mesmo
> pacote e monta com a própria cópia do jogo.

## 2. Radmin (uma vez)

1. Os dois instalam e abrem o Radmin VPN.
2. Quem hospeda: **Rede → Criar rede** (nome e senha). O amigo: **Rede → Entrar numa rede existente**, com o mesmo nome e
   a mesma senha.
3. Cada um vê o próprio IP `26.x.x.x` no topo da janela do Radmin. **O amigo precisa do IP de quem hospeda.**

## 3. Quem hospeda

1. Abra o jogo e aperte **F3 → aba Online**:
   - **Seu nick:** 3 a 16 letras, números, `_` ou `-`;
   - **Hospedar servidor neste PC:** **Sim**.
2. **Feche e abra o jogo de novo.** As escolhas do F3 valem ao reabrir.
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
- [ ] F3 → Online: nick preenchido e **Hospedar: Sim**; jogo **reaberto** depois disso.
- [ ] Na primeira abertura, o Windows perguntou pelo Python e você liberou **redes públicas**.
- [ ] O `online_servidor.log` (ao lado do `port_settings.ini`) tem a linha `no ar: PlayerConnect http://26.x...:10050`.
- [ ] Nenhum outro servidor aberto (um segundo jogo com Hospedar=Sim, ou o servidor à mão): as portas ficam ocupadas.
- [ ] Teste do amigo: no PC dele, `ping 26.x.x.x` de quem hospeda responde.
- [ ] Todos entram no Quick Play **antes de acabar a contagem** de 15 s. Depois da largada a sala fecha para quem chega:
  ela só reabre quando todos saírem.

## 4. Amigo

1. **F3 → aba Online**:
   - **Seu nick:** precisa ser diferente do nick de quem hospeda;
   - **IP do servidor:** o IP `26.x` de quem hospeda;
   - **Hospedar servidor neste PC:** **Não**.
2. Feche e abra o jogo de novo.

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
- **Ainda não existe fim de corrida:** a sala fica em corrida até todos saírem. Para outra corrida, todos saem para o
  pod e entram de novo no Quick Play.

## 7. Se não entrar

- **O Quick Play não acha nada ou dá erro de conexão:** confira se o jogo foi reaberto depois do F3. A janela de texto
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
