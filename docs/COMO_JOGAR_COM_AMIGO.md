# LittleBigPlanet Karting no PC: guia da PREVIEW (teste entre amigos)

Esta pasta é o **port**: o launcher, o recompilador e o código do projeto. **Ela não traz nada do jogo**: nem EBOOT,
nem pacotes, nem áudio, nem texturas, nem chaves. Quem monta o jogo é o **seu PC**, a partir da **sua** cópia de
*LittleBigPlanet Karting* e da **sua** licença (`.rap`). O jogo ainda tem problemas conhecidos (veja o `README_PT.md`). Para o online (rede local/Radmin VPN), veja `docs\COMO_JOGAR_ONLINE_RADMIN.md`.

## 1. O que você precisa
- **Windows 10 ou 11 (64 bits)** e placa de vídeo com **DirectX 12** (driver atualizado).
- **Processador de 4 núcleos ou mais** e **16 GB de RAM** (com 8 GB monta, mas devagar).
- **~20 GB livres** no disco da pasta do port (o código traduzido e a compilação ocupam espaço) e mais ~1 GB no disco do
  Windows se o launcher precisar instalar programas.
- **Python 3.11 ou mais novo, com tkinter** (python.org, marcando "tcl/tk and IDLE"). O atalho avisa se não achar.
- **O jogo**: *LittleBigPlanet Karting* **digital americano (NPUA80848)** com a licença `.rap`. Dois jeitos de apontar:
  - instalado no **RPCS3** (o launcher acha sozinho a pasta `dev_hdd0\game\NPUA80848` e a `.rap` em
    `dev_hdd0\home\00000001\exdata`); ou
  - os **arquivos `.pkg`** do jogo (e das atualizações, se tiver) numa pasta, mais a `.rap` (botões *Pasta dos .pkg…* e
    *Licença .rap…*).
  O port usa a **versão 1.20**. Se o seu jogo estiver numa versão anterior, o launcher aplica as atualizações da sua
  pasta ou pergunta se pode baixá-las do servidor da Sony.

## 2. Primeira vez: PREPARAR (uma vez só, 15 a 60 min)
1. Descompacte o zip numa pasta **sua**, de preferência curta e sem acento (ex.: `D:\LBPKarting`).
2. Dê dois cliques em **`Abrir Launcher.exe`**. Se o Windows avisar (SmartScreen): *Mais informações → Executar assim mesmo*.
3. **OPÇÕES → Preparar → PREPARAR O JOGO.** As etapas aparecem com ✓ uma a uma:
   - *Achar o jogo*, *Atualizar para a 1.20*, *Licença*, *Decriptar o EBOOT* (segundos);
   - *Programas para montar*: se faltar algum (LLVM, peças do MSVC/Windows SDK, CMake, Ninja, runtime C++ da Microsoft),
     o launcher mostra a lista, a origem oficial e o tamanho, e **pergunta antes** de instalar;
   - *Montar o jogo*: traduz o código do PS3 para o PC (alguns minutos) e **compila o `LBPKarting.exe`** (a parte longa:
     15 a 50 min, conforme o processador e a memória). O PC fica usável (prioridade baixa), mas evite jogos pesados
     nesse tempo. Medido: Ryzen 7 7700 com 32 GB, PREPARAR inteiro em 17 min, com o PC quase sem uso e as ferramentas já instaladas;
   - *Shaders*: na 1ª vez não há o que pré-compilar (segundos); depois de jogar, ele refaz o cache quando o exe muda.
   - Espaço em disco: a pasta fica com ~2,5 GB depois do PREPARAR (mais os programas, se faltarem).
4. Se fechar no meio, abra de novo e clique PREPARAR: ele continua de onde parou.

## 3. Jogar
- **JOGAR** na tela inicial do launcher. As primeiras corridas podem engasgar enquanto a placa de vídeo
  prepara os efeitos: numa delas, a imagem parou quatro vezes, de 0,15 a 0,25 segundo.
- Controle: DualShock 4, DualSense ou Xbox funcionam; o teclado também (veja OPÇÕES → Controles).
- No jogo: **F3** abre o menu do port (gráficos, áudio), **F9** mostra o fps.
- Gráficos, resolução, áudio e idioma ficam em **OPÇÕES**.

## 4. Se travar ou der problema
| Sintoma | O que fazer |
|---|---|
| O jogo **congela na largada** (o pod ou a pista param, sem resposta) | Não vimos mais isso nas versões recentes. Feche o jogo, feche programas pesados (navegador com muitas abas, outros jogos, gravação) e abra de novo. |
| PREPARAR parou com erro | A mensagem diz a etapa. Os detalhes ficam em `user\logs\montar.log`. Clique PREPARAR de novo; se repetir, mande o log. |
| "Faltam programas" e você recusou instalar | Clique PREPARAR de novo e aceite, ou instale à mão o que a lista pede. |
| Tela preta por alguns segundos na 1ª vez | Normal: o cache de shaders está sendo feito. |
| Antivírus apagou ou bloqueou o `LBPKarting.exe` | Ponha a pasta do port nas exceções do antivírus e clique PREPARAR de novo. |

**O que mandar quando pedir ajuda:** os arquivos mais novos de `user\logs\` (`last_run.log`, `montar.log`,
`preparo_tempos.txt`) e, se puder, um print da tela.

## 5. Importante
- **Não repasse a pasta montada** (`work\`, `build\`, `user\`): depois do PREPARAR ela tem código gerado do **seu** jogo.
  O zip original é o que pode circular entre os amigos que têm o jogo.
- Seus saves ficam em `user\hdd0\home\00000001\savedata`.
