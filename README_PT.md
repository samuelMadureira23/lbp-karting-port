# LittleBigPlanet Karting no PC (port)

**[Read in English](README.md)**

Port não oficial e nativo para Windows do **LittleBigPlanet Karting** (PS3), feito por recompilação estática com o
[ps3recomp](https://github.com/sp00nznet/ps3recomp). O código do jogo de PS3 é traduzido para C/C++ e compilado para o
seu PC; as bibliotecas do sistema do PS3 são reescritas. Não é um emulador.

> ## Estado: experimental
> É uma prévia. Dá para correr até o fim, mas espere engasgos, erros e fechamentos. **Só uma pista foi testada a fundo.**
> Veja o [CHANGELOG](CHANGELOG.md).

<p align="center">
  <img src="docs/img/largada.jpg" width="49%" alt="A largada">
  <img src="docs/img/corrida.jpg" width="49%" alt="Corrida na The Wedding">
  <img src="docs/img/giro.jpg" width="49%" alt="Um giro de 360 graus">
  <img src="docs/img/historia.jpg" width="49%" alt="O planeta da história">
</p>
<p align="center"><sub>Imagens do port rodando no PC.</sub></p>

**Este projeto não distribui nenhum arquivo do jogo.** Você precisa da sua própria cópia e da sua própria licença.

## O que você precisa

- Windows 10 ou 11, 64 bits, e uma placa de vídeo com DirectX 12 e driver atualizado.
- **A sua cópia americana do LittleBigPlanet Karting**, em uma das duas edições. As de outras regiões não servem.
  - **Digital (NPUA80848)**: os seus arquivos `.pkg` e **a sua licença** (o arquivo `.rap`), ou o jogo já instalado no RPCS3.
  - **Disco (BCUS98254)**: a pasta com a sua ISO, já descriptografada, ou com a `PS3_GAME`. Não precisa de `.rap`. O launcher
    não mexe com a criptografia do disco.
- O launcher só usa o que você fornece; nunca baixa, cria ou contorna licença, e a licença não sai do seu PC.
- O jogo precisa estar na versão 1.20. O launcher usa as atualizações que você tiver, ou pergunta antes de baixá-las do
  servidor oficial da Sony.
- [Python 3.11 ou mais novo](https://www.python.org/downloads/), com *tcl/tk* marcado. O launcher é feito em Python.
- Internet na primeira vez: o launcher lista as ferramentas de compilação que faltam, com a origem e o tamanho, e só
  instala se você aceitar.
- 16 GB de RAM recomendados e cerca de 20 GB livres em disco durante a montagem (a pasta pronta ocupa cerca de 3 GB).
- Só para o online: [Radmin VPN](https://www.radmin-vpn.com).

### Desempenho medido

O requisito mínimo de hardware **ainda não foi definido**. Todos os números vêm de um PC só (Ryzen 7 7700, 32 GB,
RTX 5070), em **2560x1440**, em uma corrida: *The Wedding*, do modo história.

- Média entre **54 e 61 fps**, conforme o PC estava mais ou menos ocupado.
- Os momentos mais lentos (1% low) ficaram entre **29 e 38 fps**. Não são 60 fps constantes.
- O limite é o processador, não a placa de vídeo. Com uma CPU mais lenta, o jogo roda mais devagar.

Outras pistas, outros PCs e placa de vídeo integrada não foram medidos.

## Como instalar

Baixe o zip na [página de versões](../../releases).

1. Extraia o zip numa pasta curta e sua (fora do OneDrive), por exemplo `C:\Jogos\LBPKarting`.
2. Abra **`Abrir Launcher.exe`**. Se o Windows avisar que protegeu o computador, clique em *Mais informações* > *Executar
   assim mesmo*.
3. Vá em **OPÇÕES** > **Preparar** > **PREPARAR O JOGO**. Ele acha o jogo e a licença e monta o jogo no seu PC. É uma vez
   só e leva de 20 a 60 minutos (42 minutos no PC acima, com ele também ocupado com outras tarefas).
4. Clique em **JOGAR**.

A sua pasta original do jogo não é alterada. Os saves ficam em `user\`, dentro da pasta do port. **A primeira
corrida trava bastante**: com o cache de shaders ainda vazio, o jogo parou por 1 a 2 segundos várias vezes na primeira que rodamos.

Guia completo: [docs/COMO_JOGAR_COM_AMIGO.md](docs/COMO_JOGAR_COM_AMIGO.md).

**Não repasse a pasta depois do PREPARAR** (`work\`, `build\`, `user\`): ela tem código gerado do *seu* jogo. Passe o zip
original.

## Controles

Controles Xbox, DualShock 4 e DualSense funcionam e podem ser remapeados no launcher. Teclado padrão:

| PS3 | Teclado | PS3 | Teclado |
|---|---|---|---|
| Direção / menus | W A S D | Analógico direito | Setas |
| ✕ | K ou Espaço | ○ | L ou Esc |
| □ | J | △ | I |
| R1 | O | L1 | U |
| R2 | P | L2 | Y |
| Start | Enter | Select | Backspace |

No jogo: **F3** abre o menu do port, **F9** mostra o fps.

## Online (experimental)

O online é um experimento inicial, pelo Radmin VPN. O servidor é nosso, vem no pacote e roda no PC de quem hospeda; nada
passa pelos servidores da Sony. Até agora, duas cópias do jogo no **mesmo** PC já correram juntas. Dois PCs separados **não**
foram testados, e o fim da corrida online ainda não funciona.

Guia: [docs/COMO_JOGAR_ONLINE_RADMIN.md](docs/COMO_JOGAR_ONLINE_RADMIN.md).

## O que foi testado

A abertura, o Pod, o menu da história e a corrida *The Wedding* (história e versus), da largada à tela de resultado, muitas
vezes. **As outras pistas, o editor de fases e a tela dividida não foram conferidos.**

## Problemas conhecidos

- A imagem pode parar por uns 0,2 segundo, de vez em quando, em algumas corridas. Sabemos onde acontece; ainda não foi
  consertado.
- O jogo pode fechar sozinho. Vimos isso uma vez numa versão de teste e não achamos a causa.
- O carregamento ou a largada podem travar, principalmente com o PC ocupado. Feche o jogo e abra de novo.
- Na *The Wedding*, contornamos uma piscada do fundo desenhando um pouco mais do que o PS3 desenha.
- Alguns antivírus podem bloquear o `LBPKarting.exe`, porque ele acabou de ser compilado no seu PC.

## Versões

- **`vX.Y.Z-expN`** (pré-lançamento): novidades, com menos teste.
- **`vX.Y.Z`**: estável. Ainda não há versão estável pública.

O launcher pode procurar versões novas aqui, confere o SHA-256 do que baixa e mantém os saves e as configurações.

## Relatar problemas

No launcher: **OPÇÕES** > **Relatar problema**. Ele gera um `.zip` com os registros, sem arquivos do jogo nem a sua licença,
e não envia nada sozinho. Anexe numa [Issue](../../issues). Veja [CONTRIBUTING.md](CONTRIBUTING.md).

## Sobre este repositório

Aqui ficam o launcher, a receita de montagem e o servidor local do online. O fonte do runtime e do projeto do jogo vai
dentro do pacote de cada versão (`src\`), com as licenças próprias.

## Créditos e licença

- [ps3recomp](https://github.com/sp00nznet/ps3recomp), de sp00nznet (MIT), base do runtime e do recompilador.
- [RPCS3](https://github.com/RPCS3/rpcs3): o fonte dele foi consultado para saber como o PS3 se comporta e para comparar
  resultados. O pacote não inclui código do RPCS3; só duas tabelas de números do SPU têm os valores dele: veja
  [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md).
- O decodificador ATRAC3 vem do FFmpeg, pelo PPSSPP (LGPL-2.1-or-later).

O código deste repositório está sob a [licença MIT](LICENSE). Partes de terceiros mantêm as licenças delas: veja
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

*LittleBigPlanet*, *LittleBigPlanet Karting*, *PlayStation* e *PS3* são marcas dos seus donos. Este é um projeto de fãs, sem
vínculo nem aval da Sony Interactive Entertainment, da Media Molecule ou da United Front Games.
