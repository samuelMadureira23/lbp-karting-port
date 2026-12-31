# Changelog

All notable changes to the LittleBigPlanet Karting PC port. / Mudanças de cada versão do port.

## v0.1.1

**EN**
- **First Stable version.** The game is the same as in v0.1.1-exp21: story and Versus races, from the start to the podium.
- **Performance on our PC** (Ryzen 7 7700, RTX 5070, at 2560x1440, with the 60 limit), on The Wedding, from the story mode:
  - little else running: an average of 60 frames per second, and 42 in the slowest moments (1% low);
  - only 4 cores enabled: an average of 59 and a 1% low of 34;
  - measured in v0.1.1-exp20, which had one more performance change: only 6 cores enabled, 60 and 46; only 2 cores, 43 to 45 and 22 to 23; other programs using 4 to 6 cores, 59 to 60 and 32 to 51; processor at 95%, 52 and 19. This version may run a little slower.
- **Group online over Radmin VPN:** everyone in the room lands in the same pod, races the level the room's owner picks and comes back together. Replay repeats the level for everyone. Everyone needs the same version.
  - If your friend's game closes, they open it again and rejoin the group. In the middle of a race, they can only get in once whoever created the room returns to the pod. If they pick Return to Pod before whoever created the room, the game warns that they will leave the group. It is fine to confirm: they rejoin by themselves once whoever created the room also returns to the pod.
  - If whoever created the room closes the game, you both close it and create another one.
  - We tested it with two copies of the game open on one PC. In this version: one race, Replay, going back to the pod, and a friend who closes the game mid-race and rejoins the group. In v0.1.1-exp18: 5 levels in a row, one of them a battle, with an automatic driver. The group has not been tested on two PCs, or with 3 or 4 players.
- **Coming from v0.1.1-exp20 or exp21,** just update. From any other version, press PREPARE after updating. Your save and settings are kept.
- Found a bug? In the launcher: OPTIONS > Report a problem. It creates a file for you to attach on GitHub and does not send anything by itself.
- Known issues:
  - in the first races, the picture can stop for up to about 0.25 seconds. In the first minutes after PREPARE, before the race, it can stop for longer: in 4 tests, three had no stop above half a second, and the other had two, of about 0.5 and 0.6 seconds;
  - if a track uses an effect that PREPARE has not built, the screen can stop for 1 to 3 seconds the first time;
  - the game can close by itself: it happened twice in test builds, on December 23 and 24, and we have not found the cause;
  - online, Quick Play closed one player's game in v0.1.1-exp14. exp15 brought a fix, but we could not reproduce that exact case to be sure;
  - loading a track can freeze. The last time we saw it in a published version was v0.1.1-exp8, and exp9 fixed that cause;
  - on Turtle Island, the water shows grey patches with stepped edges;
  - on The Wedding, we work around a background flicker by drawing a little more than the PS3 does;
  - some antivirus programs may block `LBPKarting.exe`, because it was just compiled on your PC;
  - we have not checked the other tracks one by one, split screen in this version, or the level editor;
  - we have not tested AMD or Intel graphics cards;
  - DualSense over Bluetooth was tested only with simulated controller data.

**PT**
- **Primeira versão Estável.** O jogo é o mesmo da v0.1.1-exp21: corridas da história e do Versus, da largada ao pódio.
- **Desempenho no nosso PC** (Ryzen 7 7700, RTX 5070, em 2560x1440, com o limite de 60), na The Wedding, do modo história:
  - com pouca coisa aberta ao lado: média de 60 quadros por segundo, e 42 nos momentos mais lentos (1% low);
  - com só 4 núcleos ligados: média de 59 e 1% low de 34;
  - medido na v0.1.1-exp20, que tinha uma mudança de desempenho a mais: só 6 núcleos ligados, 60 e 46; só 2 núcleos, 43 a 45 e 22 a 23; outros programas usando de 4 a 6 núcleos, 59 a 60 e 32 a 51; processador a 95%, 52 e 19. Esta versão pode andar um pouco menos.
- **Online em grupo pelo Radmin VPN:** quem está na sala cai no mesmo pod, corre a fase que o dono da sala escolher e volta junto. O Replay repete a fase para todos. Todos precisam da mesma versão.
  - Se o jogo do seu amigo fechar, ele abre de novo e volta ao grupo. No meio de uma corrida, ele só consegue entrar quando quem criou a sala voltar ao pod. Se ele escolher Return to Pod antes de quem criou a sala, o jogo avisa que ele vai sair do grupo. Pode confirmar: ele volta ao grupo sozinho quando quem criou a sala também voltar ao pod.
  - Se quem criou a sala fechar o jogo, os dois fecham e criam outra.
  - Testamos com dois jogos abertos num PC só. Nesta versão: uma corrida, o Replay, a volta ao pod e o amigo que fecha no meio da corrida e volta ao grupo. Na v0.1.1-exp18: 5 fases seguidas, uma delas uma batalha, com piloto automático. Em dois PCs, ou com 3 ou 4 jogadores, o grupo ainda não foi testado.
- **Se você vem da v0.1.1-exp20 ou da exp21,** é só atualizar. De qualquer outra versão, aperte PREPARAR depois de atualizar. O save e os ajustes ficam.
- Achou um erro? No launcher: OPÇÕES > Relatar problema. Ele gera um arquivo para você anexar no GitHub e não envia nada sozinho.
- Problemas conhecidos:
  - nas primeiras corridas, a imagem pode parar por até uns 0,25 segundo. Nos primeiros minutos depois do PREPARAR, antes da corrida, pode parar por mais tempo: em 4 testes, três não tiveram parada acima de meio segundo, e o outro teve duas, de cerca de 0,5 e 0,6 segundo;
  - se uma pista usar um efeito que o PREPARAR não deixou pronto, a tela pode parar de 1 a 3 segundos na primeira vez;
  - o jogo pode fechar sozinho: aconteceu duas vezes em versões de teste, em 23 e 24 de dezembro, e não achamos a causa;
  - no online, o Quick Play fechou o jogo de um jogador na v0.1.1-exp14. A exp15 trouxe um conserto, mas não conseguimos repetir aquele caso para ter certeza;
  - o carregamento de uma pista pode congelar. A última vez que vimos numa versão publicada foi na v0.1.1-exp8, e a exp9 consertou aquela causa;
  - na Turtle Island, a água mostra manchas cinza com degraus;
  - na The Wedding, contornamos uma piscada do fundo desenhando um pouco mais do que o PS3 desenha;
  - alguns antivírus podem bloquear o `LBPKarting.exe`, porque ele acabou de ser compilado no seu PC;
  - não conferimos as outras pistas uma por uma, a tela dividida desta versão nem o editor de fases;
  - não testamos placas de vídeo AMD ou Intel;
  - o DualSense por Bluetooth foi testado só com dados simulados do controle.

## v0.1.1-exp21 (experimental)

**EN**
- **Stretched confetti and sparks fixed:** in v0.1.1-exp18, exp19 and exp20, the confetti on the podium was drawn as long streaks across the screen. During play, sparks and debris from an explosion could do the same. This was our bug, not a problem with your graphics card. They are back to normal: we turned off one of the performance changes that came in v0.1.1-exp18.
- **If you already play v0.1.1-exp20, you do not need to press PREPARE again.** Coming from any other version, press PREPARE: the launcher rebuilds the game on your PC. Your save and settings are kept.
- Everything else is the same as in v0.1.1-exp20, with the same known issues.

**PT**
- **Confetes e faíscas esticados, corrigido:** nas versões v0.1.1-exp18, exp19 e exp20, os confetes do pódio apareciam como riscos compridos atravessando a tela. Durante o jogo, as faíscas e os pedaços de uma explosão podiam fazer o mesmo. Era um defeito nosso, não da sua placa de vídeo. Voltaram ao normal: desligamos uma das mudanças de desempenho que entraram na v0.1.1-exp18.
- **Se você já joga a v0.1.1-exp20, não precisa apertar PREPARAR de novo.** Vindo de qualquer outra versão, aperte PREPARAR: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- O resto é igual ao da v0.1.1-exp20, com os mesmos problemas conhecidos.

## v0.1.1-exp20 (experimental)

**EN**
- **Online, a friend who drops can come back:** if your friend's game closes, they open it again from ONLINE and rejoin the group. If they pick Return to Pod before you, this version should bring them back too, but we have not tested that yet. Before, you both had to close the game.
  - You both need this version.
  - If whoever created the room closes the game, you both close it and create another one.
  - We tested it on a single PC, with two copies of the game open. We have not tried it on two PCs, or with 3 or 4 players. Please tell us how it went.
- **Press PREPARE after updating,** whichever version you come from: the launcher rebuilds the game on your PC. Your save and settings are kept.
- Outside online play, the game is the same as in v0.1.1-exp19, with the same known issues.

**PT**
- **Online, o amigo que cai volta:** se o jogo do seu amigo fechar, ele abre de novo pelo ONLINE e entra outra vez no grupo. Se ele escolher Return to Pod antes de você, esta versão também deve trazê-lo de volta, mas isso ainda não testamos. Antes, os dois precisavam fechar o jogo.
  - Os dois precisam desta versão.
  - Se quem criou a sala fechar o jogo, os dois fecham e criam outra.
  - Testamos em um PC só, com dois jogos abertos. Em dois PCs ou com 3 ou 4 jogadores ainda não. Conte como foi.
- **Aperte PREPARAR depois de atualizar,** venha de que versão vier: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- Fora do online, o jogo é igual ao da v0.1.1-exp19, com os mesmos problemas conhecidos.

## v0.1.1-exp19 (experimental)

**EN**
- **Online, Replay after a group race:** it used to freeze both games. Now, when whoever created the room picks **Replay**, you both race the same level again.
  - Whoever creates the room needs this version, because the fix runs on that PC. It is best if you both update.
  - We tested it four times, on two levels, on a single PC, with two copies of the game open. Two of those had a simulated bad network. We have not tried it on two PCs, with 3 or 4 players, or inside a battle. Please tell us how it went.
- **Online, several levels in a row:** on a single PC, with two copies of the game, the group played 5 levels in a row, one of them a battle, without closing the game.
- **Online, your friend has not shown up:** the launcher's main screen now tells you the likely reason: the tutorial is not finished, a port is closed, the other PC does not answer, or Windows Firewall is blocking Python. It only tells you; it does not change anything in Windows.
- **DualSense over Bluetooth:** the launcher's controls screen misread its buttons. This version has a fix, tested only with simulated controller data, not with a real controller.
- If you already play v0.1.1-exp18, you do not need to press PREPARE again. Coming from an older version, press PREPARE: the launcher rebuilds the game on your PC. Your save and settings are kept.
- Known issue: if either of you closes the game midway, whether it is the friend or whoever created the room, that player cannot get back into the group. To race together again, you both need to close the game and open the room again.
- The game itself is the same as in v0.1.1-exp18, and its other known issues are still there.

**PT**
- **Online, Replay depois da corrida em grupo:** ele travava os dois jogos. Agora, quando quem criou a sala escolhe **Replay**, os dois correm a mesma fase de novo.
  - Quem cria a sala precisa desta versão, porque o conserto roda no PC dele. O melhor é os dois atualizarem.
  - Testamos quatro vezes, em duas fases, em um PC só, com dois jogos abertos. Duas foram com a rede ruim simulada. Em dois PCs, com 3 ou 4 jogadores ou dentro de uma batalha ainda não. Conte como foi.
- **Online, várias fases seguidas:** em um PC só, com dois jogos, o grupo jogou 5 fases seguidas, uma delas uma batalha, sem fechar o jogo.
- **Online, o amigo não aparece:** a tela inicial do launcher agora diz o motivo provável: tutorial não terminado, porta fechada, o outro PC sem resposta ou o Firewall do Windows bloqueando o Python. Ele só avisa: não muda nada no Windows.
- **DualSense por Bluetooth:** a tela de controles do launcher lia errado os botões dele. Esta versão traz um conserto, testado só com dados simulados do controle, não com um controle de verdade.
- Se você já joga a v0.1.1-exp18, não precisa apertar PREPARAR de novo. Se vem de uma versão mais antiga, aperte PREPARAR: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- Problema conhecido: se um dos dois fechar o jogo no meio, seja o amigo ou quem criou a sala, ele não consegue voltar para o grupo. Para correr juntos de novo, os dois precisam fechar o jogo e abrir a sala outra vez.
- O jogo em si é igual ao da v0.1.1-exp18, com os outros problemas conhecidos dela.

## v0.1.1-exp18 (experimental)

**EN**
- After updating, press PREPARE again: the launcher rebuilds the game on your PC. Your save and settings are kept.
- **Less work for your processor.** On our 8-core PC, on one track and with no frame limit, the game used about 9% less CPU (from 42% to 38% in Task Manager). The frame rate did not clearly change. We have not measured the whole set on 4-core PCs yet.
- **Fewer pauses the first time.** PREPARE now uses a list of what the graphics card needs to build before the game starts. The first time someone opens the game, pauses longer than half a second went down in our test: without the list there were 3, adding up to 2 s; with it, none in 2 races and 2 in the third, the longest 0.6 s. That was on our PC, on one track and an NVIDIA card. For this to work, PREPARE has to run again, and it takes 20 to 25 seconds longer on our PC.
- **Online:** both players need the same version. If one of you is still on an older one, update it before playing together: we have not tested the two versions with each other.
- **Online on the Stable channel:** if you already have the Experimental channel installed, the ONLINE screen now tells you to switch to it, instead of only saying your game is outdated.
- Known issue: **do not use Replay after a group race.** It freezes both games, and the only way out is to close them. Use **Return to Pod** and pick the level again.
- Known issue: on Turtle Island, the water still shows grey patches with stepped edges.
- Known issue: on other tracks and graphics cards, which we have not measured yet, the first game after PREPARE can still freeze for a moment on loading screens.
- Known issue: if a track uses an effect that PREPARE has not built yet, the screen can stop for 1 to 3 seconds the first time it appears. After that it is saved.

**PT**
- Depois de atualizar, aperte PREPARAR de novo: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- **Menos trabalho para o processador.** No nosso PC de 8 núcleos, numa pista e sem limite de quadros, o jogo gastou cerca de 9% menos processador (de 42% para 38% no Gerenciador de Tarefas). A taxa de quadros não mudou de forma clara. Ainda não medimos o conjunto em PCs de 4 núcleos.
- **Menos paradas na primeira vez.** O PREPARAR agora usa uma lista do que a placa de vídeo precisa montar antes do jogo. Na primeira vez que alguém abre o jogo, as paradas acima de meio segundo diminuíram no nosso teste: sem a lista foram 3, somando 2 s; com ela, nenhuma em 2 corridas e 2 na terceira, a maior de 0,6 s. Foi no nosso PC, numa pista e numa placa NVIDIA. Para valer, o PREPARAR precisa rodar de novo, e demora de 20 a 25 segundos a mais no nosso PC.
- **Online:** os dois jogadores precisam da mesma versão. Se um de vocês ainda está numa mais antiga, atualize antes de jogar junto: não testamos uma versão com a outra.
- **Online no canal Estável:** se você já tem o canal Experimental instalado, a tela ONLINE agora manda trocar para ele, em vez de só dizer que o seu jogo é antigo.
- Problema conhecido: **não use o Replay no fim da corrida em grupo.** Ele trava os dois jogos, e só se sai fechando os dois. Use **Return to Pod** e escolha a fase de novo.
- Problema conhecido: na Turtle Island, a água ainda mostra manchas cinza com degraus.
- Problema conhecido: em outras pistas e placas de vídeo, que ainda não medimos, a primeira partida depois do PREPARAR ainda pode congelar por um momento nas telas de carga.
- Problema conhecido: se uma pista usar um efeito que o PREPARAR ainda não deixou pronto, a tela pode parar de 1 a 3 segundos na primeira vez que ele aparece. Depois ele fica guardado.

## v0.1.1-exp17 (experimental)

**EN**
- **Online, the same pod:** if your friend raced a level on their own while waiting for you and then went back to the pod, they got stuck and never joined you. This is fixed.
  - Whoever creates the room needs this version, because the fix runs on that PC. It is best if you both update.
  - We tested it on a single PC, with two copies of the game open, once in each case: the friend who raced alone and came back, and the friend who joined after you. We have not tried it on two PCs yet: please tell us how it went.
- If you already play v0.1.1-exp16, you do not need to press PREPARE again. Coming from an older version, press PREPARE: the launcher rebuilds the game on your PC. Your save and settings are kept.
- Nothing else changes from v0.1.1-exp16, and its known issues are still there. **Do not use Replay after a group race:** it freezes both games. Use **Return to Pod** and pick the level again.

**PT**
- **Online, no mesmo pod:** se o amigo corria uma fase sozinho enquanto esperava você e depois voltava ao pod, ele ficava preso e não entrava no seu. Consertado.
  - Quem cria a sala precisa desta versão, porque o conserto roda no PC dele. O melhor é os dois atualizarem.
  - Testamos em um PC só, com dois jogos abertos, uma vez de cada jeito: o amigo que correu sozinho e voltou, e o amigo que entrou depois. Em dois PCs ainda não testamos: conte como foi.
- Se você já joga a v0.1.1-exp16, não precisa apertar PREPARAR de novo. Se vem de uma versão mais antiga, aperte PREPARAR: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- O resto é igual à v0.1.1-exp16, com os mesmos problemas conhecidos. **Não use o Replay no fim da corrida em grupo:** ele trava os dois jogos. Use **Return to Pod** e escolha a fase de novo.

## v0.1.1-exp16 (experimental)

**EN**
- After updating, press PREPARE again: the launcher rebuilds the game on your PC. Your save and settings are kept.
- **Online: both players in the same pod.** Whoever creates the room waits in their own pod, and the friend shows up next to them. The creator picks the story level on the pod computer, and both go together.
  - Both players need the same version, v0.1.1-exp16. If one of you has an older one, update it. Until then only **Quick Play** works, under **Other options** on the ONLINE screen.
  - New players start with the tutorial: the pod only opens after it.
  - After the race, the creator picks **Return to Pod** and you go back together. If the guest picks it first, they leave the group.
  - Each game saves its own progress. A guest who has not unlocked the level yet can still race it, but it does not count in their save: it stays locked when they play alone.
  - It does not matter which of you reaches the pod first. The friend first loads into their own pod, and can take up to half a minute to show up in yours.
  - The room waits 10 minutes for your friend. If it takes longer, close the game and create another room.
  - Before opening the game from ONLINE, the launcher backs up your save and keeps the last 5 copies, in `user\backups\online`.
  - **Do not use Replay after a group race:** it freezes both games, and the only way out is to close them. Use **Return to Pod** and pick the level again.
  - Windows Firewall on the creator's PC must allow Python on private and public networks. Ports, only on that PC: TCP 10050, 10501, 10505 and 10510; UDP 53, 10660, 50002 and 50003. UDP 50003 is new, for the pod. No router setup is needed with Radmin.
  - We tested this on a single PC, with two copies of the game open. We have not tried it on two PCs yet: please tell us how it went.
- **DualSense over Bluetooth:** the sticks worked, but the buttons did nothing and the d-pad was stuck up. This version has a fix, tested only with simulated controller data, not with a real controller. If you have one, please tell us whether it works.
- Known issue: on Turtle Island, the water still shows grey patches with stepped edges.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro).
- Known issue: if a track uses an effect that PREPARE has not built yet, the screen can stop for 1 to 3 seconds the first time it appears. After that it is saved.

**PT**
- Depois de atualizar, aperte PREPARAR de novo: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- **Online: os dois jogadores no mesmo pod.** Quem cria a sala espera no próprio pod, e o amigo aparece ao lado. Quem criou escolhe a fase da história no computador do pod, e os dois vão juntos.
  - Os dois precisam da mesma versão, a v0.1.1-exp16. Se um de vocês tiver uma anterior, atualize. Até lá, só o **Quick Play** funciona, em **Outras opções** da tela ONLINE.
  - Quem nunca jogou começa pelo tutorial: o pod só abre depois dele.
  - Depois da corrida, quem criou a sala escolhe **Return to Pod** e os dois voltam juntos. Se o convidado escolher antes, ele sai do grupo.
  - Cada jogo grava o seu progresso. O convidado que ainda não abriu a fase corre normalmente, mas ela não conta no save dele: continua fechada quando ele jogar sozinho.
  - Tanto faz quem chega primeiro ao pod. O amigo carrega antes o pod dele, e pode levar até meio minuto para aparecer no seu.
  - A sala espera o amigo por 10 minutos. Se ele demorar mais, feche o jogo e crie outra.
  - Antes de abrir o jogo pelo ONLINE, o launcher copia o seu save e guarda as 5 últimas cópias, em `user\backups\online`.
  - **Não use o Replay no fim da corrida em grupo:** ele trava os dois jogos, e só se sai fechando os dois. Use **Return to Pod** e escolha a fase de novo.
  - No PC de quem cria a sala, o Firewall do Windows precisa permitir o Python em redes privadas e públicas. Portas, só nesse PC: TCP 10050, 10501, 10505 e 10510; UDP 53, 10660, 50002 e 50003. A UDP 50003 é nova, do pod. Com o Radmin, não precisa mexer no roteador.
  - Nossos testes foram em um PC só, com dois jogos abertos. Em dois PCs ainda não testamos: conte como foi.
- **DualSense por Bluetooth:** os analógicos funcionavam, mas os botões não respondiam e o direcional ficava preso para cima. Esta versão traz um conserto, testado só com dados simulados do controle, não com um controle de verdade. Se você tem um, conte se funcionou.
- Problema conhecido: na Turtle Island, a água ainda mostra manchas cinza com degraus.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista).
- Problema conhecido: se uma pista usar um efeito que o PREPARAR ainda não deixou pronto, a tela pode parar de 1 a 3 segundos na primeira vez que ele aparece. Depois ele fica guardado.

## v0.1.1-exp15 (experimental)

**EN**
- After updating, press PREPARE again: the launcher rebuilds the game on your PC. Your save and settings are kept.
- **Online: two bugs fixed.** Both showed up in v0.1.1-exp14.
  - Sometimes the race did not end, even after everyone had finished. Now the player who created the room closes the race.
  - If you left the race and pressed **Quick Play** while the other player was still in it, your game closed. Now the game only says it found no match: wait for the other player to leave and try again.
  - Only the player who **creates** the room needs the new version for these fixes to work. Even so, please update both.
- **Create room** now lets you pick the **track** for the first race and how many **computer karts** join, from 0 to 6. After the first race, the track comes from the vote.
- **Dark roads:** fixed. On some tracks, such as Turtle Island, Sky Loops and Sugar Rush, the ground was much darker than on PS3.
- In the F3 menu, the frame limit is now called **Frames per second** and offers 30 or 60, as in the launcher. The performance graph follows the limit you chose.
- The game no longer waits forever when it runs out of room to prepare an image. We only saw that freeze in one of our own tests, with settings players do not use.
- If the ground on any track still looks dark, too bright or has the wrong texture, please tell us which track it was.
- Known issue: on Turtle Island, the water still shows grey patches with stepped edges.
- Known issue: in one of our 40 track openings, the ground showed thin coloured stripes for about 3 seconds during the start countdown, and then went back to normal.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro).
- Known issue: if a track uses an effect that PREPARE has not built yet, the screen can stop for 1 to 3 seconds the first time it appears. After that it is saved. Earlier versions already did this.

**PT**
- Depois de atualizar, aperte PREPARAR de novo: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- **Online: dois erros consertados.** Os dois apareceram na v0.1.1-exp14.
  - Às vezes a corrida não acabava, mesmo com todo mundo na chegada. Agora quem criou a sala encerra a corrida.
  - Se você saísse da corrida e apertasse **Quick Play** com o outro jogador ainda nela, o seu jogo fechava. Agora o jogo só avisa que não achou partida: espere o outro sair e tente de novo.
  - Só quem **cria** a sala precisa da versão nova para esses consertos valerem. Mesmo assim, atualizem os dois.
- **Criar sala** agora deixa escolher a **pista** da primeira corrida e quantos **karts do computador** entram, de 0 a 6. Depois da primeira corrida, a pista sai da votação.
- **Estradas escuras:** consertado. Em algumas pistas, como Turtle Island, Sky Loops e Sugar Rush, o chão saía bem mais escuro do que no PS3.
- No menu F3, o limite de quadros agora se chama **Quadros por segundo** e oferece 30 ou 60, igual ao launcher. O gráfico de desempenho segue o limite que você escolheu.
- O jogo não espera mais para sempre se faltar espaço para preparar uma imagem. Só vimos essa trava num teste nosso, com ajustes diferentes dos do jogador.
- Se o chão de alguma pista ainda parecer escuro, claro demais ou com a textura errada, avise dizendo a pista.
- Problema conhecido: na Turtle Island, a água ainda mostra manchas cinza com degraus.
- Problema conhecido: em uma das nossas 40 aberturas de pista, o chão mostrou riscos coloridos finos por uns 3 segundos, na contagem da largada, e depois voltou ao normal.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista).
- Problema conhecido: se uma pista usar um efeito que o PREPARAR ainda não deixou pronto, a tela pode parar de 1 a 3 segundos na primeira vez que ele aparece. Depois ele fica guardado. As versões anteriores já faziam isso.

## v0.1.1-exp14 (experimental)

**EN**
- After updating, press PREPARE again: the launcher rebuilds the game on your PC. Your save and settings are kept.
- Frames per second: in Graphics you can choose 30 (same as PS3) or 60. The default is now 60, locked: the game does not go above it. On a slower PC it may run below. If you used "Unlimited", it becomes 60.
- **Online rooms (in testing):** the launcher has a new **ONLINE** button. It lists the rooms of friends on the same Radmin VPN network, with no IP to type. Both need the same version of the port.
  - One player clicks **Create room**; the other finds it in the list and clicks **Join room**. In both games: **pod computer > Community > Quick Play**. The race starts 15 seconds after both are ready.
  - If you create the room and Windows asks about Python, allow it on private and public networks. The room closes when the creator's game closes.
  - **Computer karts** (an option under Create room, off by default): 6 karts, to fill 8 with two players. The race closes 30 seconds after the first kart finishes, even a computer one; anyone still racing shows as DNF.
  - Tested with two copies on one PC, not yet between two PCs. With computer karts, one race went through to the results; a second race in a row ran until the first kart finished, but we did not see its results.
  - The guide (in Portuguese) is `docs/COMO_JOGAR_ONLINE_RADMIN.md`. The normal **PLAY** button still starts the game offline.
- Less work for the processor during the race: we rewrote three parts that used to imitate the PS3. One works on any PC. The other two turn on by themselves on processors with AVX2 and FMA3 (most of them since 2013); on others, those two stay as before.
  - **With the whole processor** (Ryzen 7700, 1440p, one story race): without a frame limit, about 7% more frames per second on average (between 6% and 8%) and about 9% less processor work per frame. With the 60 limit, now the default, you will not see more frames: what changes is that the processor works less. We have not measured how much less yet.
  - **With the same processor limited to 4 cores:** about 6% less work per frame, and from 62 to 66 frames per second on average, also without a frame limit. That was measured with two of the three parts.
  - Gains on other PCs may differ.
- If anything on the track disappears, flickers or shows the wrong texture, or a character looks bent, please tell us which track it was: this is the part that changed.
- Known issue: in one of our 40 track openings, the ground showed thin coloured stripes for about 3 seconds during the start countdown, and then went back to normal.
- Known issue: on Turtle Island, the water still shows grey patches with stepped edges, and the road is much darker than it should be. The fix for the road is being tested for a later version.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro).

**PT**
- Depois de atualizar, aperte PREPARAR de novo: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- Quadros por segundo: em Gráficos você escolhe 30 (igual ao PS3) ou 60. O padrão agora é 60, travado: o jogo não passa disso. Num PC mais fraco ele pode ficar abaixo. Quem usava "Sem limite" passa para 60.
- **Online por salas (em teste):** o launcher tem um botão novo, **ONLINE**. Ele mostra as salas dos amigos que estão na mesma rede do Radmin VPN, sem digitar IP. Os dois precisam da mesma versão do port.
  - Um clica em **Criar sala**; o outro acha a sala na lista e clica em **Entrar na sala**. Nos dois jogos: **computador do pod > Community > Quick Play**. A corrida larga 15 segundos depois que os dois estiverem prontos.
  - Quem cria a sala: se o Windows perguntar pelo Python, permita em redes privadas e públicas. A sala fecha quando o jogo de quem criou fecha.
  - **Karts do computador** (opção em Criar sala, desligada por padrão): 6 karts, para completar 8 com dois jogadores. A corrida fecha 30 segundos depois do primeiro kart a chegar, mesmo se for do computador; quem não chegou até lá aparece como DNF.
  - Testado com dois jogos no mesmo PC, ainda não entre dois PCs. Com os karts do computador, uma corrida foi até o resultado; a segunda seguida correu até o primeiro kart chegar, mas não vimos o resultado dela.
  - O guia está em `docs/COMO_JOGAR_ONLINE_RADMIN.md`. O **JOGAR** normal continua fora do online.
- Menos trabalho para o processador durante a corrida: refizemos três partes que imitavam o PS3. Uma vale em qualquer PC. As outras duas ligam sozinhas em processadores com AVX2 e FMA3 (a maioria desde 2013); nos outros, essas duas seguem como antes.
  - **Com o processador inteiro** (Ryzen 7700, 1440p, uma corrida da história): sem limite de quadros, cerca de 7% mais quadros por segundo em média (entre 6% e 8%) e cerca de 9% menos trabalho do processador por quadro. Com o limite de 60, que agora é o padrão, você não vê quadros a mais: o que muda é o processador trabalhar menos. Quanto menos, ainda não medimos.
  - **Com o mesmo processador limitado a 4 núcleos:** cerca de 6% menos trabalho por quadro, e de 62 para 66 quadros por segundo em média, também sem limite de quadros. Essa medida foi feita com duas das três partes.
  - Em outros PCs o ganho pode ser diferente.
- Se qualquer coisa da pista sumir, piscar ou aparecer com a textura errada, ou um personagem aparecer torto, avise dizendo a pista: foi essa parte que mudou.
- Problema conhecido: em uma das nossas 40 aberturas de pista, o chão mostrou riscos coloridos finos por uns 3 segundos, na contagem da largada, e depois voltou ao normal.
- Problema conhecido: na Turtle Island, a água ainda mostra manchas cinza com degraus, e a estrada sai bem mais escura do que deveria. O conserto da estrada está em teste para uma próxima versão.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista).

## v0.1.1-exp13 (experimental)

**EN**
- After updating, press PREPARE again: the launcher rebuilds the game on your PC. Your save and settings are kept.
- Fixed: after opening about 33 tracks without closing the game, the next track could look broken on screen. We opened 40 tracks in a row in the same session and it did not happen again.
- Controller vibration: the game now talks to Windows only when the vibration changes, not on every request. This path has not run on a real Xbox-type controller yet, so please tell us if you notice hitches or if the vibration feels wrong.
- Known issue: in one of our 40 track openings, the ground showed thin coloured stripes for about 3 seconds during the start countdown, and then went back to normal.
- Known issue: on Turtle Island, the water still shows grey patches with stepped edges, and the road is much darker than it should be. We found the cause of the dark road, and the fix is being tested for a later version.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro). It did not happen during the race.

**PT**
- Depois de atualizar, aperte PREPARAR de novo: o launcher monta o jogo outra vez no seu PC. O save e os ajustes ficam.
- Consertado: depois de abrir umas 33 pistas sem fechar o jogo, a pista seguinte podia aparecer desfeita na tela. Abrimos 40 pistas seguidas no mesmo jogo aberto e não aconteceu mais.
- Vibração do controle: o jogo agora só chama o Windows quando a vibração muda, e não a cada pedido. Esse caminho ainda não rodou num controle de verdade do tipo Xbox: se sentir engasgos ou a vibração estranha, avise.
- Problema conhecido: em uma das nossas 40 aberturas de pista, o chão mostrou riscos coloridos finos por uns 3 segundos, na contagem da largada, e depois voltou ao normal.
- Problema conhecido: na Turtle Island, a água ainda mostra manchas cinza com degraus, e a estrada sai bem mais escura do que deveria. Achamos a causa da estrada escura, e o conserto está em teste para uma próxima versão.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista). Não aconteceu durante a corrida.

## v0.1.1-exp12 (experimental)

**EN**
- The game uses less CPU: about 6% less in our test race (story, 1440p, one PC, three pairs of races). The part that works out which pieces of the scenery are hidden is now PC code. We have not proven a gain in fps yet.
- The result of that step is the same as before: we compared both on two tracks, 368,640 times on each, with no difference.
- Your PC builds the game again after this update. Your save and settings are kept.
- If you use an Xbox-type controller and notice hitches when it vibrates, please tell us: that path has not run on a real controller yet.
- Known issue: on Turtle Island, the water still shows grey patches with stepped edges, and the ground is darker than it should be. We are looking for the cause.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro). It did not happen during the race.

**PT**
- O jogo usa menos processador: cerca de 6% menos na nossa corrida de teste (história, 1440p, um PC, três pares de corridas). Trocamos por código de PC a parte que descobre quais peças do cenário estão escondidas. O ganho em fps ainda não foi provado.
- O resultado do cálculo é o mesmo de antes: comparamos os dois em duas pistas, 368.640 vezes em cada, sem nenhuma diferença.
- O seu PC monta o jogo de novo depois desta atualização. O save e os ajustes ficam.
- Se você usa controle do tipo Xbox e sentir engasgos com a vibração, avise: esse caminho ainda não rodou num controle de verdade.
- Problema conhecido: na Turtle Island, a água ainda mostra manchas cinza com degraus, e o chão sai mais escuro do que deveria. Estamos procurando a causa.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista). Não aconteceu durante a corrida.

## v0.1.1-exp11 (experimental)

**EN**
- The American disc edition (BCUS98254) now works. In "Game folder…", choose the folder with the ISO or with PS3_GAME. The ISO must already be decrypted: the launcher does not handle disc keys. No .rap is needed. Tested with one disc copy: story races from start to results.
- Saves are separate in each edition, as on the PS3: a digital save does not show up in the disc edition.
- Vibration: the game's commands now reach the controller. It works with controllers that Windows sees as Xbox (XInput). PlayStation controllers connected directly still do not vibrate. We checked it in the logs and have not felt it on a real controller yet, so tell us how it goes.
- Online: the launcher warns when your friend's PC uses a different version of the port. Tested only inside one PC.
- Speed: we expect no change.
- Your PC builds the game again after this update. Your save and settings are kept.
- Known issue: on Turtle Island, the water still shows grey patches with stepped edges, and the ground is darker than it should be. We are looking for the cause.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro). It did not happen during the race.

**PT**
- A edição americana de disco (BCUS98254) agora funciona. Em "Pasta do jogo…", escolha a pasta que tem a ISO ou a PS3_GAME. A ISO precisa estar já descriptografada: o launcher não mexe com chave de disco. Não precisa de .rap. Testamos com uma cópia do disco: corridas da história, da largada ao resultado.
- O save é separado em cada edição, como no PS3: o save da digital não aparece na de disco.
- Vibração: os comandos do jogo agora chegam ao controle. Funciona nos controles que o Windows vê como Xbox (XInput). Controle de PlayStation ligado direto ainda não vibra. Conferimos pelos registros e ainda não sentimos num controle de verdade, então conte para a gente como ficou.
- Online: o launcher avisa quando o PC do amigo usa outra versão do port. Testado só dentro de um PC.
- Velocidade: não esperamos mudança.
- O seu PC monta o jogo de novo depois desta atualização. O save e os ajustes ficam.
- Problema conhecido: na Turtle Island, a água ainda mostra manchas cinza com degraus, e o chão sai mais escuro do que deveria. Estamos procurando a causa.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista). Não aconteceu durante a corrida.

## v0.1.1-exp10 (experimental)

**EN**
- Water above 720p: reflections are back in the right place. Before, they were drawn stretched, in blocks. We checked with photos at 1440p on Turtle Island. At 720p, the default, nothing changes.
- PREPARE now tells you when the game you chose is another edition (for example, the disc version), when the .rap file is not a real license, and which folder to pick.
- Speed: we expect no change. In four races with a test build, the average was about 2% lower. Two races of the same version can differ by more than that, so we cannot say it is slower or faster.
- Your PC builds the game again after this update. Your save and settings are kept.
- Known issue: on Turtle Island, the water still shows grey patches with stepped edges, and the ground is darker than it should be. We are looking for the cause.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro). We saw it on a busy PC, with a graphics driver that had nothing stored. It did not happen during the race.

**PT**
- Água acima de 720p: o reflexo volta ao lugar certo. Antes ele saía esticado, em blocos. Conferimos com fotos em 1440p na Turtle Island. Em 720p, o padrão, nada muda.
- O PREPARAR agora avisa quando o jogo escolhido é de outra edição (a de disco, por exemplo), quando o arquivo .rap não é uma licença de verdade, e qual pasta escolher.
- Velocidade: não esperamos mudança. Em quatro corridas com uma versão de teste, a média saiu uns 2% menor. Duas corridas da mesma versão chegam a variar mais do que isso, então não dá para dizer que ficou mais lenta nem mais rápida.
- O seu PC monta o jogo de novo depois desta atualização. O save e os ajustes ficam.
- Problema conhecido: na Turtle Island, a água ainda mostra manchas cinza com degraus, e o chão sai mais escuro do que deveria. Estamos procurando a causa.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista). Vimos isso num PC ocupado, com a placa de vídeo sem nada guardado. Não aconteceu durante a corrida.

## v0.1.1-exp9 (experimental)

**EN**
- Fixed the freeze while loading the 6th race of the same session. Our video code was writing zeros over the game's memory. Without the fix, the game froze in 3 of 3 tests. With it, we ran 8 races in a row twice, with no freeze. We have not tested more than 8 races in one session.
- Speed: we have not yet measured this version against the previous one.
- Your PC builds the game again after this update. Your save and settings are kept.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro). We saw it on a busy PC, with a graphics driver that had nothing stored. It did not happen during the race.
- Known issue: at resolutions above 720p, water can be drawn wrong (its reflections and transparency read the wrong part of the screen). We found this in our code and have not photographed it in the game yet. 720p, the default, is not affected. A fix is planned for the next version.

**PT**
- Consertamos a trava ao carregar a 6ª corrida da mesma sessão. O nosso código de vídeo escrevia zeros por cima da memória do jogo. Sem o conserto, o jogo travou em 3 de 3 testes. Com ele, fizemos 8 corridas seguidas duas vezes, sem travar. Não testamos mais de 8 corridas na mesma sessão.
- Velocidade: ainda não medimos esta versão contra a anterior.
- O seu PC monta o jogo de novo depois desta atualização. O save e os ajustes ficam.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista). Vimos isso num PC ocupado, com a placa de vídeo sem nada guardado. Não aconteceu durante a corrida.
- Problema conhecido: em resoluções acima de 720p, a água pode sair errada (o reflexo e a transparência usam o ponto errado da tela). Achamos isso no nosso código e ainda não fotografamos no jogo. Em 720p, o padrão, não acontece. O conserto está previsto para a próxima versão.

## v0.1.1-exp8 (experimental)

**EN**
- Fixed the endless loading on the first game: starting a new game and watching the story film to the end could leave you stuck before the tutorial. The game reserved memory for each task and never gave it back. In our tests with the fix, 5 of 5 new games reached the tutorial, 3 of them with the full film.
- Fewer stops the first time you play: PREPARE now also builds the pixel effects from your own disc copy. In 3 of our story races, on 2 tracks, no effect had to be built during the race. On Sky Loops, 2 were still built on the spot. We have not measured every track.
- Because of that, PREPARE takes longer: 1 to 2 more minutes on our PC.
- Funk Hole: we fixed internal errors the game was logging on this track. We saw no difference on screen.
- Your PC builds the game again after this update. Your save and settings are kept.
- Known issue: on the very first game after PREPARE, the screen can freeze for 1 to 3 seconds in two loading moments (entering the Pod and the track intro). We saw it in 2 of 2 tests with a graphics driver that had nothing stored, on a busy PC. It did not happen during the race. A fix is planned for the next version.
- Known issue: the game freezes while loading the 6th race of the same session (3 of 3 tests, always on The Wedding; it probably happens on any track). Until this is fixed, close the game and open it again every 4 or 5 races.

**PT**
- Consertamos o carregamento sem fim da primeira partida: quem começava um jogo novo e assistia ao filme da história até o fim podia ficar preso antes do tutorial. O jogo reservava memória para cada tarefa e nunca devolvia. Nos nossos testes com o conserto, 5 de 5 partidas novas abriram o tutorial, 3 delas com o filme inteiro.
- Menos paradas na primeira vez que você joga: o PREPARAR agora monta também os efeitos de pixel da sua cópia do jogo. Em 3 corridas nossas da história, em 2 pistas, nenhum efeito precisou ser montado durante a corrida. Em Sky Loops, 2 ainda foram montados na hora. Não medimos todas as pistas.
- Por isso o PREPARAR demora mais: 1 a 2 minutos a mais no nosso PC.
- Funk Hole: corrigimos erros internos que o jogo registrava nessa pista. Não vimos diferença na tela.
- O seu PC monta o jogo de novo depois desta atualização. O save e os ajustes ficam.
- Problema conhecido: na primeira partida depois do PREPARAR, a tela pode congelar de 1 a 3 segundos em dois momentos de carga (a entrada no Pod e a apresentação da pista). Vimos isso em 2 de 2 testes com a placa de vídeo sem nada guardado, num PC ocupado. Não aconteceu durante a corrida. O conserto está planejado para a próxima versão.
- Problema conhecido: o jogo trava ao carregar a 6ª corrida da mesma sessão (3 de 3 testes, sempre em The Wedding; é provável que aconteça em qualquer pista). Até o conserto sair, feche e abra o jogo a cada 4 ou 5 corridas.

## v0.1.1-exp7 (experimental)

**EN**
- Less work for the processor: finding the closest point of the track is now done by code written for the PC. In our tests, with the same program and only this switched on and off, the race used less processor. We have not measured the frame rate gain yet.
- Fewer stops the first time you play: PREPARE now also builds the vertex effects from your own disc copy. In our test on The Wedding, in the first race after preparing, the stops of more than half a second went from 13 or 14 to 0. That is three races before and three after, on one PC and one track; we have not measured other tracks, and on another PC it can still stop. Short stops remain: in two first races after preparing from scratch we counted 18 and 31 of them, from 0.05 to 0.11 second; in the races after that, 0 to 6, the longest 0.13 second. PREPARE takes about 1 minute more on our PC, and can take longer on yours.
- The nickname you set in the launcher (Online tab) now also appears in story mode.
- Your PC builds the game again after this update. Your save and settings are kept.

**PT**
- Menos trabalho para o processador: achar o ponto mais próximo da pista agora é feito por código escrito para o PC. Nos nossos testes, com o mesmo programa e só essa peça ligada e desligada, a corrida usou menos processador. O ganho em quadros por segundo ainda não foi medido.
- Menos paradas na primeira vez que você joga: o PREPARAR agora também monta os efeitos de vértice da sua cópia do jogo. No nosso teste em The Wedding, na primeira corrida depois de preparar, as paradas de mais de meio segundo foram de 13 ou 14 para 0. São três corridas antes e três depois, num PC só e numa pista só; não medimos as outras pistas, e em outro PC ainda pode parar. Paradas curtas continuam: em duas primeiras corridas depois de preparar do zero contamos 18 e 31, de 0,05 a 0,11 segundo; nas corridas seguintes, de 0 a 6, a maior de 0,13 segundo. O PREPARAR leva cerca de 1 minuto a mais no nosso PC, e pode levar mais no seu.
- O apelido que você põe no launcher (aba Online) agora aparece também na história.
- O seu PC monta o jogo de novo depois desta atualização. O save e os ajustes ficam.

## v0.1.1-exp6 (experimental)

**EN**
- A more complete fix for the rare fault that could erase a drawing command: in the race where we counted, 5 commands that would have been erased were saved.
- The game log (`last_run.log`) is now written separately. In one of our tests, where we held that write for 4 seconds, the old version froze the picture for as long and the new one did not. It is one possible cause of the long stops, not the only one: we saw a 0.35 second stop that did not come from it. A 4 second stop and a close on the results screen, seen in tests of earlier versions, still have no known cause.
- The player name is now right online, instead of "6 6". The same mistake wrote a few bytes to the wrong place in the game's memory; we do not know if it caused other faults. Story mode still shows a default name: the launcher nickname comes in the next version.
- Split screen: scenery could show less detail, such as the wall slats at the start of The Wedding. Fixed, and checked in the game with 2 players.
- Online (in testing): with two games on the same PC, the race goes through to the podium, both return to the room and the second race starts. We have not tested between two PCs yet. Speed of this version: not measured yet. The first time after installing, the picture still stops while effects are built: in our test, with the PC busy with other programs, 36 times for more than half a second, 45 seconds in total, the longest about 4 seconds; about 14 of them were inside the first race. On a new PC it can stop more.

**PT**
- Conserto mais completo do defeito raro que podia apagar um comando de desenho: na corrida em que contamos, 5 comandos que seriam apagados foram salvos.
- O registro do jogo (`last_run.log`) agora é gravado à parte. Num teste nosso em que seguramos essa gravação por 4 segundos, a versão antiga parava a imagem pelo mesmo tempo e a nova não parou. É uma causa possível das paradas longas, não a única: vimos uma parada de 0,35 segundo que não veio dele. Seguem sem causa uma parada de 4 segundos e um fechamento na tela de resultado, vistos em testes de versões anteriores.
- O nome do jogador aparece certo no online, no lugar de "6 6". O mesmo erro gravava alguns bytes no lugar errado da memória do jogo; não sabemos se isso causava outros defeitos. Na história ainda aparece um nome padrão: o apelido do launcher fica para a próxima versão.
- Tela dividida: objetos do cenário podiam aparecer com menos detalhe, como as ripas das paredes na largada de The Wedding. Corrigido e conferido no jogo com 2 jogadores.
- Online (em teste): com dois jogos no mesmo PC, a corrida vai até o pódio, os dois voltam à sala e a segunda corrida começa. Entre dois PCs ainda não testamos. Velocidade desta versão: ainda não medida. Na primeira vez depois de instalar, a imagem ainda para enquanto os efeitos são montados: no nosso teste, com o PC ocupado por outros programas, 36 vezes por mais de meio segundo, 45 segundos somados, a maior de cerca de 4 segundos; cerca de 14 delas foram dentro da primeira corrida. Num PC novo pode parar mais.

## v0.1.1-exp5 (experimental)

**EN**
- Image effects already built are kept in a single file, and the game reuses video memory instead of creating it again every frame.
- Fixes one of the causes of a rare fault that could erase a drawing command. It happened in test races, but nobody saw the fault on screen. What is left is for a future version.
- First time after installing: in a test on our PC, the picture stopped 36 times for more than half a second, from the menus to the results: 37 seconds in total, the longest about 3 seconds. On a new PC it can stop more.
- In an earlier test, with an almost identical version, the game closed on the results screen. Someone may have closed the window; we could not confirm it. It did not happen in 20 test races of the final version.

**PT**
- Os efeitos de imagem já montados ficam num arquivo só, e o jogo reaproveita a memória de vídeo em vez de recriá-la a cada quadro.
- Conserta uma das causas de um defeito raro que podia apagar um comando de desenho. Ele aconteceu em corridas de teste, mas ninguém viu a falha na tela. O que ainda falta fica para uma próxima versão.
- Primeira vez depois de instalar: num teste no nosso PC, a imagem parou 36 vezes por mais de meio segundo, dos menus ao resultado: 37 segundos somados, a maior de cerca de 3 segundos. Num PC novo pode parar mais.
- Num teste anterior, com uma versão quase igual, o jogo fechou na tela de resultado. Pode ter sido alguém fechando a janela; não confirmamos. Em 20 corridas de teste da versão final isso não aconteceu.

## v0.1.1-exp4 (experimental)

**EN**
- The game is faster: from about 61 to about 74 fps, measured at 1440p on the story race THEWEDDING, with the PC free and the game itself driving.
- With other heavy programs open the game is slower: in our tests on a busy PC, the average was between 36 and 69 fps.
- PREPARE no longer says the image effects are ready when it prepared none.
- In the first race after installing, the picture still stops about 10 times, more than 10 seconds in total (the longest, close to 3 seconds), while the game builds those effects.
- What can go wrong: in 1 of 20 test races in story mode the picture stopped for 4 seconds and later for 2, and the race went on. Stops like this already happened in earlier versions; all the ones we measured had other games open at the same time. We do not know the cause yet.

**PT**
- O jogo ficou mais rápido: de cerca de 61 para cerca de 74 fps, medido em 1440p na corrida THEWEDDING da história, com o PC livre e o próprio jogo dirigindo.
- Com outros programas pesados abertos o jogo fica mais lento: nos testes com o PC cheio, a média ficou entre 36 e 69 fps.
- O PREPARAR não diz mais que os efeitos de imagem estão prontos quando não preparou nenhum.
- Na primeira corrida depois de instalar, a imagem ainda para cerca de 10 vezes, mais de 10 segundos somados (a maior, perto de 3 segundos), enquanto o jogo monta esses efeitos.
- O que pode dar errado: em 1 de 20 corridas de teste da história a imagem parou por 4 segundos e depois por 2, e a corrida seguiu. Paradas assim já aconteciam em versões anteriores; todas as que medimos foram com outros jogos abertos ao mesmo tempo. Ainda não sabemos a causa.

## v0.1.1-exp3 (experimental)

**EN**
- First public version: a launcher that builds the port on your PC from your own copy of the game.
- Fixed a bug in the game's sound queue that could freeze or close a race.
- The part that translates the game's visual effects for the graphics card was written from scratch by this project.
- Known: in the first race, with the shader cache still empty, the game stopped for 1 to 2 seconds several times (measured).
- Known: the picture may stop for about 0.2 seconds in some races.

**PT**
- Primeira versão pública: um launcher que monta o port no seu PC a partir da sua cópia do jogo.
- Consertada uma falha na fila de som do jogo que podia travar ou fechar a corrida.
- A parte que traduz os efeitos visuais do jogo para a placa de vídeo foi escrita do zero por este projeto.
- Conhecido: na primeira corrida, com o cache de shaders ainda vazio, o jogo parou por 1 a 2 segundos várias vezes (medido).
- Conhecido: a imagem pode parar por uns 0,2 segundo em algumas corridas.
