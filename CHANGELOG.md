# Changelog

All notable changes to the LittleBigPlanet Karting PC port. / Mudanças de cada versão do port.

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
