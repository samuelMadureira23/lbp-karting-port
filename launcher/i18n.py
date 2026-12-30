"""Idioma do launcher do LBP Karting (molde do All-Stars i18n.py): inglês (padrão) e português.

Os textos do launcher são escritos em português e passam por t(); em inglês, t() devolve a tradução desta tabela.
O teste (test_launcher.I18nTests / test_dlc_install) cobra tradução de todo texto novo: needs_translation() é a regra.
"""
import nucleo as _nucleo  # noqa: E402

OTHER = {}            # T-347: outros idiomas (o motor do nucleo le OTHER); o Karting tem so ingles e portugues

# T-347: motor do nucleo (LANGS, _lang, set_lang, lang, t, SAME, needs_translation)
_nucleo.carregar_em(globals(), "i18n_motor")


class Msg(str):
    """T-482: mensagem com dados dentro. É a frase pronta em português (vale como str em qualquer lugar) e guarda o molde,
    para t() dar a mesma frase em inglês. Um dado que também é Msg é traduzido junto. Msg.junta() põe várias em linhas."""
    def __new__(cls, molde, **dados):
        m = super().__new__(cls, molde.format(**dados))
        m.molde, m.dados, m.partes = molde, dados, ()
        return m

    @classmethod
    def junta(cls, partes, sep="\n"):
        m = super().__new__(cls, sep.join(partes))
        m.partes, m.sep = tuple(partes), sep
        return m


_t_motor = t  # noqa: F821  (vem do motor)


def t(text):
    if not isinstance(text, Msg):
        return _t_motor(text)
    if text.partes:
        return text.sep.join(t(p) for p in text.partes)
    return _t_motor(text.molde).format(**{k: t(v) if isinstance(v, Msg) else v for k, v in text.dados.items()})


# T-347: dados do port, por cima dos do motor (que traz os idiomas e o SAME do All-Stars)
LANGS = {"English": "en", "Português": "pt"}
# Escritos IGUAIS nos dois idiomas (marca, valor técnico): não precisam de tradução.
SAME = {"Online", "Shaders", "RAP", "DualShock 4", "DualSense (PS5)", "Xbox / XInput"}

EN = {
    "Estável": "Stable",
    "Experimental": "Experimental",
    "Versão experimental: traz a novidade logo, mas pode ter falhas. Seu save é copiado antes da primeira partida de cada versão nova.": "Experimental version: it brings the news sooner but may have faults. Your save is copied before the first game of each new version.",
    "Já estava tudo atualizado.": "Everything was already up to date.",
    "Você está na versão mais recente.": "You are on the latest version.",
    "Você está na versão mais recente": "You are on the latest version",
    "Pronto: {n} atualização(ões) aplicada(s).": "Done: {n} update(s) applied.",
    "Esta é a pasta de desenvolvimento (git): atualize pelo git, não pelo launcher.": "This is the development folder (git): update it with git, not with the launcher.",
    "PREPARAR O JOGO": "PREPARE THE GAME",
    "Copiar detalhes": "Copy details",
    "Detalhes copiados. Cole numa mensagem para quem te passou o jogo.": "Details copied. Paste them in a message to whoever gave you the game.",
    "O GitHub limitou as consultas deste endereço de internet (comum em internet compartilhada). Tente de novo em 1 hora.": "GitHub limited the requests from this internet address (common on shared internet). Try again in 1 hour.",
    "Não achei a versão publicada no GitHub (o repositório da atualização está certo?).": "I could not find the published version on GitHub (is the update repository right?).",
    "O GitHub respondeu com erro; tente de novo mais tarde.": "GitHub answered with an error; try again later.",
    "A conexão segura com o GitHub foi recusada (antivírus ou proxy que inspeciona HTTPS?). Libere o Python no antivírus ou desligue a verificação de HTTPS dele e tente de novo.": "The secure connection to GitHub was refused (an antivirus or proxy that inspects HTTPS?). Allow Python in the antivirus or turn off its HTTPS scanning and try again.",
    "O GitHub demorou demais para responder; tente de novo.": "GitHub took too long to answer; try again.",
    "Sem internet: o endereço github.com não foi encontrado.": "No internet: the address github.com was not found.",
    "A resposta do GitHub veio estranha; tente de novo mais tarde.": "GitHub's answer looked odd; try again later.",
    "Sem conexão com o GitHub (internet, firewall ou antivírus bloqueando o Python?).": "No connection to GitHub (internet, firewall or an antivirus blocking Python?).",
    "A troca dos arquivos falhou no meio; voltei ao kit anterior e nada mudou. Feche o jogo e tente de novo.": "Replacing the files failed halfway; I went back to the previous kit and nothing changed. Close the game and try again.",
    "A troca dos arquivos falhou e não consegui voltar tudo agora. Feche o launcher e abra de novo: ele termina a volta ao kit anterior.": "Replacing the files failed and I could not undo everything now. Close the launcher and open it again: it will finish going back to the previous kit.",
    "Falta espaço livre no disco para atualizar. Libere espaço no disco do kit e tente de novo.": "Not enough free disk space to update. Free some space on the kit's drive and try again.",
    "A conexão caiu no meio do download e não consegui continuar. Confira a internet e tente de novo (ele continua de onde parou).": "The connection dropped in the middle of the download and I could not continue. Check the internet and try again (it continues where it stopped).",
    "O arquivo baixado está corrompido ou incompleto. Nada foi alterado. Tente de novo; se repetir, baixe o kit do site do projeto.": "The downloaded file is corrupted or incomplete. Nothing was changed. Try again; if it repeats, download the kit from the project's site.",
    "O pacote da atualização tem arquivos que ele não deveria ter. Por segurança nada foi alterado.": "The update package has files it should not have. For safety nothing was changed.",
    "O jogo continua aberto. Feche o jogo e clique em Atualizar de novo.": "The game is still open. Close the game and click Update again.",
    "O GitHub mandou o launcher em círculos (redirecionamento sem fim). Tente de novo mais tarde.": "GitHub sent the launcher in circles (endless redirect). Try again later.",
    "O jogo está aberto: feche-o para terminar a atualização (espero até {m} min).": "The game is open: close it to finish the update (I will wait up to {m} min).",
    "Conexão falhou ({erro}). Nova tentativa {n} de {m} em {s} s...": "Connection failed ({erro}). Attempt {n} of {m} in {s} s...",
    "Continuando o download de onde parou ({mb:.1f} MB já baixados)...": "Continuing the download where it stopped ({mb:.1f} MB already downloaded)...",
    "O servidor ignorou o pedido de continuar; baixando de novo do começo.": "The server ignored the resume request; downloading again from the start.",
    "Procurando atualizações em github.com/{repo} ...": "Looking for updates at github.com/{repo} ...",
    "Baixando {nome} ...": "Downloading {nome} ...",
    "Aplicando {nome} ...": "Applying {nome} ...",
    "  {n} arquivo(s).": "  {n} file(s).",
    "Testar a conexão": "Test the connection",
    "Testando a conexão...": "Testing the connection...",
    "Resultado do teste de conexão": "Connection test result",
    "Conexão com o GitHub: tudo certo.": "Connection to GitHub: all good.",
    "LittleBigPlanet Karting — port para PC": "LittleBigPlanet Karting — PC port",
    "Versão 1.20 (NPUA80848). Use a SUA cópia do jogo.": "Version 1.20 (NPUA80848). Use YOUR copy of the game.",
    "Início": "Home",
    "Online": "Online",
    "Avançado": "Advanced",
    "Jogo": "Game",
    "Licença": "License",
    "Pacotes": "Packages",
    "não encontrado": "not found",
    "jogo {b} + {u} atualizações": "game {b} + {u} updates",
    "JOGAR": "PLAY",
    "Preparando…": "Preparing…",
    "Erro": "Error",
    "Achar o jogo": "Find the game",
    "Atualizar para a 1.20": "Update to 1.20",
    "Licença (.rap)": "License (.rap)",
    "Decriptar o EBOOT": "Decrypt the EBOOT", "Programas para montar": "Build tools",
    "Montar o jogo (lift + compilar)": "Build the game (lift + compile)",
    "Shaders": "Shaders",
    "Em breve.": "Coming soon.",
    "O protocolo online do Karting ainda não foi levantado; os servidores da Sony estão fechados.": "The Karting online protocol has not been mapped yet; Sony's servers are closed.",
    "Criar sala": "Create room",
    "Entrar em uma sala": "Join a room",
    "Pasta do jogo…": "Game folder…",
    "Licença .rap…": "License .rap…",
    "Pasta dos .pkg…": "Package folder…",
    "Adicionar DLC…": "Add DLC…",
    "Procurar atualizações": "Check for updates",
    "Refazer os shaders": "Redo the shaders",
    "Abrir a pasta de logs": "Open the logs folder",
    "O jogo não está na 1.20. Baixar {n} atualização(ões) da Sony ({mb:.0f} MB)?": "The game is not on 1.20. Download {n} update(s) from Sony ({mb:.0f} MB)?",
    "O executável do port ({exe}) ainda não existe nesta pasta.": "The port executable ({exe}) is not in this folder yet.",
    "Pronto para jogar.": "Ready to play.",
    "DLCs ativadas: {n} direito(s).": "DLCs activated: {n} entitlement(s).",
    "Nenhum direito de DLC novo.": "No new DLC entitlements.",
    "{n} comprada(s) sem .rap: escolha também o .rap.": "{n} purchased item(s) without a .rap: also choose the .rap.",
    "Biblioteca de shaders apagada; ela é refeita no próximo PREPARAR.": "Shader library deleted; it is rebuilt on the next PREPARE.",
    "não serve": "not usable",
    "disco": "disc", "digital": "digital", "Estados Unidos": "United States", "Europa": "Europe", "Japão": "Japan", "Ásia": "Asia", "Coreia": "Korea",
    "{codigo} ({tipo}, {regiao})": "{codigo} ({tipo}, {regiao})",
    "{codigo} ({tipo})": "{codigo} ({tipo})",
    "ERRO: {pasta} não é o LBP Karting digital americano ({certo})": "ERROR: {pasta} is not the American digital LBP Karting ({certo})",
    "Achei {achados} em {onde}. Essa edição não serve: o port só funciona com as edições americanas do LittleBigPlanet Karting, a digital ({certo}) e a de disco ({disco}).": "Found {achados} in {onde}. That edition does not work: the port only works with the American editions of LittleBigPlanet Karting, the digital one ({certo}) and the disc one ({disco}).",
    "{u} atualizações": "{u} updates",
    "não precisa (disco)": "not needed (disc)",
    "Montando o jogo a partir do disco (pode levar alguns minutos)...": "Building the game from the disc (may take a few minutes)...",
    "Decriptando o EBOOT do disco...": "Decrypting the disc's EBOOT...",
    "Disco montado: {n} arquivos.": "Disc installed: {n} files.",
    "espaço livre insuficiente: precisa de {n} GB, tem {tem} GB": "not enough free space: needs {n} GB, has {tem} GB",
    "{nome} está incompleto ou estragado": "{nome} is incomplete or damaged",
    "{nome}: a ISO está incompleta ou estragada": "{nome}: the ISO is incomplete or damaged",
    "{nome} não é uma ISO de disco": "{nome} is not a disc ISO",
    "{nome} não tem PS3_GAME/PARAM.SFO: não é um disco de PS3": "{nome} has no PS3_GAME/PARAM.SFO: it is not a PS3 disc",
    "{nome} ainda está com a criptografia do disco: o launcher só lê a ISO já aberta ou a pasta com PS3_GAME.": "{nome} still has the disc encryption: the launcher only reads an already decrypted ISO or the folder with PS3_GAME.",
    "{nome}: falta o {big} ou o {desc} do disco (PS3_GAME/USRDIR/DATA/SCEA)": "{nome}: the disc's {big} or {desc} is missing (PS3_GAME/USRDIR/DATA/SCEA)",
    "{nome}: falta o PS3_GAME/USRDIR/EBOOT.BIN": "{nome}: PS3_GAME/USRDIR/EBOOT.BIN is missing",
    "{nome}: o {big} está incompleto": "{nome}: {big} is incomplete",
    "{nome} saiu com o tamanho errado: o disco está incompleto ou estragado": "{nome} came out with the wrong size: the disc is incomplete or damaged",
    "bloco do {big} estragado": "damaged block in {big}",
    "{desc} não reconhecido": "{desc} not recognized",
    "Não há jogo em {onde}. Em \"Pasta do jogo…\", escolha a pasta {certo}: ela tem PARAM.SFO e USRDIR dentro e, no RPCS3, fica em dev_hdd0\\game. Se o seu jogo é de disco, escolha a pasta que tem a ISO ou a PS3_GAME. Se está em .pkg, escolha a pasta dele em \"Pasta dos .pkg…\".": "There is no game in {onde}. With \"Game folder…\", choose the {certo} folder: it has PARAM.SFO and USRDIR inside and, in RPCS3, it is in dev_hdd0\\game. If your game is on disc, choose the folder that has the ISO or PS3_GAME. If it is in .pkg files, choose their folder with \"Package folder…\".",
    "Os .pkg do jogo estão em {onde}: escolha essa pasta em \"Pasta dos .pkg…\", não em \"Pasta do jogo…\".": "The game's .pkg files are in {onde}: choose that folder with \"Package folder…\", not with \"Game folder…\".",
    "{onde} já é a pasta do jogo instalado: escolha essa pasta em \"Pasta do jogo…\", não em \"Pasta dos .pkg…\".": "{onde} is already the installed game's folder: choose it with \"Game folder…\", not with \"Package folder…\".",
    "O jogo está uma pasta para dentro: em \"Pasta do jogo…\", escolha {onde}.": "The game is one folder deeper: with \"Game folder…\", choose {onde}.",
    "{nome} tem {n} bytes e não é uma licença .rap: a licença tem exatamente 16 bytes e se chama {rap}. Mudar o nome de outro arquivo para .rap não funciona.": "{nome} has {n} bytes and is not a .rap license: the license has exactly 16 bytes and is named {rap}. Renaming another file to .rap does not work.",
    "não achei o jogo: instale no RPCS3 ou escolha a pasta com o .pkg": "could not find the game: install it in RPCS3 or choose the folder with the .pkg",
    "não achei a licença .rap do jogo (exdata do RPCS3): escolha o arquivo": "could not find the game's .rap license (RPCS3 exdata): choose the file",
    "Jogo não instalado: extraindo do .pkg (pode levar alguns minutos)...": "Game not installed: extracting from the .pkg (may take a few minutes)...",
    "Decriptando o EBOOT com a sua licença...": "Decrypting the EBOOT with your license...",
    "ELF 1.20 já pronto e conferido.": "ELF 1.20 already prepared and verified.",
    "Shaders: o executável do port ainda não existe; pré-compilação fica para quando ele existir.": "Shaders: the port executable does not exist yet; precompiling waits for it.",
    "Shaders: este executável não pré-compila; o jogo compila jogando.": "Shaders: this executable does not precompile; the game compiles while playing.",
    "Shaders: falta o ELF do jogo decriptado; o jogo compila jogando.": "Shaders: the decrypted game ELF is missing; the game compiles while playing.",
    "Shaders: preparo incompleto (falta a tabela de combinações); o que faltar é compilado jogando.": "Shaders: preparation incomplete (the table of combinations is missing); the rest is compiled while playing.",
    "Shaders: o arquivo único não foi criado; o jogo usa os arquivos soltos.": "Shaders: the single file was not created; the game uses the separate files.",
    "Shaders: arquivo único pronto.": "Shaders: single file ready.",
    "Shaders: arquivo único criado; ele enche enquanto se joga.": "Shaders: single file created; it fills up while you play.",
    "Shaders: biblioteca já pronta para este executável e estes arquivos do jogo.": "Shaders: library already ready for this executable and these game files.",
    "Shaders: pré-compilando em prioridade baixa (só na 1ª vez, ou ao trocar de executável). Pode levar alguns minutos; dá para usar o PC enquanto isso.":
        "Shaders: precompiling at low priority (first time only, or when the executable changes). It may take a few minutes; you can keep using the PC.",
    "Shaders: prontos. O que faltar o jogo compila jogando.": "Shaders: ready. Anything missing is compiled while playing.",
    "o ELF decriptado não é o da 1.20": "the decrypted ELF is not the 1.20 one",
    "o EBOOT.BIN não é NPDRM (não é a versão digital)": "EBOOT.BIN is not NPDRM (not the digital version)",
    "falta a licença .rap do jogo": "the game's .rap license is missing",
    "a .rap escolhida é de outro conteúdo": "the chosen .rap is for other content",
    "Falta espaço no disco: precisa de {mb:.0f} MB, tem {livre:.0f} MB.": "Not enough disk space: needs {mb:.0f} MB, has {livre:.0f} MB.",
    "Nenhuma DLC comprada na pasta do update para este .rap ({nomes}). Escolha também o .pkg da DLC.": "No purchased DLC in the update folder for this .rap ({nomes}). Also choose the DLC's .pkg.",
    "{arquivo} é de outro jogo ({codigo}); este port é do {titulo}.": "{arquivo} is from another game ({codigo}); this port is {titulo}.",
    "{arquivo}: o pacote tem um nome de arquivo inválido ou fora da pasta ({nome}); nada foi instalado.": "{arquivo}: the package has an invalid file name or a path outside the folder ({nome}); nothing was installed.",
    "{arquivo} é uma atualização ou o jogo inteiro, não DLC. Use o botão PREPARAR O JOGO.": "{arquivo} is an update or the whole game, not DLC. Use the PREPARE THE GAME button.",
    "{arquivo} não tem conteúdo de DLC (nada dentro de USRDIR).": "{arquivo} has no DLC content (nothing inside USRDIR).",
    "Nenhum .pkg ou .edat na seleção.": "No .pkg or .edat in the selection.",
    "{arquivo}: o pacote está corrompido ou não é um .pkg do PS3 ({motivo}).": "{arquivo}: the package is corrupted or is not a PS3 .pkg ({motivo}).",
    "{arquivo}: não consegui ler o arquivo ({motivo}).": "{arquivo}: could not read the file ({motivo}).",
    "{arquivo} não é um .rap válido (um .rap tem 16 bytes).": "{arquivo} is not a valid .rap (a .rap has 16 bytes).",
    "{arquivo}: não consegui gravar na pasta do update ({motivo}).": "{arquivo}: could not write to the update folder ({motivo}).",
    "{arquivo} não é um .edat válido (cabeçalho NPD ausente).": "{arquivo} is not a valid .edat (no NPD header).",
    "Prepare o jogo 1.20 primeiro (botão PREPARAR O JOGO): a DLC é instalada dentro dele.": "Prepare the 1.20 game first (PREPARE THE GAME button): the DLC is installed inside it.",

    # pagina Controles (T-016)
    "Controles": "Controls",
    "Tipo de controle": "Controller type",
    "Automático": "Automatic",
    "Teclado": "Keyboard",
    "Detectar": "Detect",
    "Padrão": "Default",
    "Cancelar": "Cancel",
    "Clique num botão (ou numa linha) e aperte o botão novo. Esc cancela. Fica gravado em user/port_settings.ini; o teclado em user/keymap.ini.":
        "Click a button (or a row) and press the new button. Esc cancels. Saved to user/port_settings.ini; the keyboard to user/keymap.ini.",
    "Aperte o botão que faz «{a}» (Esc cancela).": "Press the button that does «{a}» (Esc cancels).",
    "Cancelado.": "Cancelled.",
    "«{a}» agora fica em {b}.": "«{a}» is now {b}.",
    "Tipo de controle salvo: {n}.": "Controller type saved: {n}.",
    "Nenhum controle encontrado agora (o teclado sempre funciona).": "No controller detected right now (the keyboard always works).",
    "Controle(s) encontrado(s): {n}. Tipo salvo: {k}.": "Controller(s) found: {n}. Type saved: {k}.",
    "Botões e teclado voltaram ao padrão.": "Buttons and keyboard are back to default.",
    "Clique numa linha e aperte a tecla (Esc cancela).": "Click a row and press the key (Esc cancels).",
    "Aperte a tecla de «{a}». (Esc cancela)": "Press the key for «{a}». (Esc cancels)",
    "«{a}» agora é {k}.": "«{a}» is now {k}.",
    "Pular": "Jump", "Ataque 1": "Attack 1", "Ataque 2": "Attack 2", "Ataque 3": "Attack 3",
    "Defender / rolar": "Block / roll", "Pegar item": "Grab item", "Super": "Super", "Pausa": "Pause",
    "Mover": "Move", "Analógico esq. ↑": "Left stick ↑", "Analógico esq. ↓": "Left stick ↓",
    "Analógico esq. ←": "Left stick ←", "Analógico esq. →": "Left stick →", "Esquiva ↑": "Dodge ↑",
    "Esquiva ↓": "Dodge ↓", "Esquiva ←": "Dodge ←", "Esquiva →": "Dodge →",

    # fonte do jogo lida em tempo de execucao (T-016)
    "Fonte do jogo: {n} (lida do seu jogo).": "Game font: {n} (read from your game).",
    "Fonte do jogo: não encontrada no seu jogo; a fonte do sistema é usada.":
        "Game font: not found in your game; the system font is used."
}

# T-312: launcher no molde do All-Stars (opções, Jogar, Avançado)
SAME |= {"VSync", "Build", "720p (1x)", "1440p (2x)", "4K (3x)", "4x", "8x", "16x", "FXAA", "Italiano"}
EN.update({
    "Abrindo o jogo… Pode levar alguns segundos (a fila espera a vaga do Dono). Para sair, feche a janela do jogo.":
        "Opening the game… It may take a few seconds (the queue waits for Dono's slot). To quit, close the game window.",
    "Abrir os logs": "Open logs",
    "O jogo ainda está sendo preparado. Se jogar agora, ele pode engasgar ou parar por alguns segundos. Jogar mesmo assim?":
        "The game is still being prepared. If you play now, it may stutter or stop for a few seconds. Play anyway?",
    "Ainda está preparando o jogo. Fechar mesmo assim?": "Still preparing the game. Close anyway?",
    "Alemão": "German", "Antisserrilhado": "Anti-aliasing", "Arquivo de teclas (teclado)": "Key file (keyboard)",
    "Canto do fps na tela": "On-screen fps corner",
    "Chaves de desempenho que vão junto ({n}):": "Performance keys sent along ({n}):",
    "Clique num botão (ou numa linha) e aperte o botão novo. Esc cancela. Fica gravado no port_settings.ini do port; o teclado em user/keymap.ini.":
        "Click a button (or a row) and press the new button. Esc cancels. Saved to the port's port_settings.ini; the keyboard to user/keymap.ini.",
    "Desligada": "Off", "Desligado": "Off", "Espanhol": "Spanish", "Falta preparar o jogo.": "The game still needs to be prepared.",
    "Fechar": "Close", "Filtro anisotrópico": "Anisotropic filter", "Francês": "French", "Gráficos": "Graphics",
    "Há mudanças não salvas.": "There are unsaved changes.", "Idioma": "Language", "Idioma do jogo": "Game language",
    "Idioma do launcher": "Launcher language", "Inferior direito": "Bottom right", "Inferior esquerdo": "Bottom left",
    "Inglês (EUA)": "English (US)",
    "JOGAR abre o LBPKarting.exe desta pasta.": "PLAY opens the LBPKarting.exe in this folder.",
    "JOGAR abre o build-dono pelo scripts\jogar_dono.ps1: vaga DONO da fila, save em work\saves\dono, cache EDAT em work\edat_cache.":
        "PLAY opens build-dono through scripts\jogar_dono.ps1: DONO queue slot, save in work\saves\dono, EDAT cache in work\edat_cache.",
    "Janela": "Window", "Janela / sem borda / tela cheia": "Window / borderless / fullscreen", "Ligado": "On",
    "Mensagens": "Messages", "Mostrar fps": "Show fps", "Mudo": "Muted", "Na tela: completo": "On screen: full",
    "Na tela: fps + gráfico": "On screen: fps + graph", "Na tela: só fps": "On screen: fps only",
    "Nenhum exe do jogo nesta pasta ainda.": "No game exe in this folder yet.", "Nitidez": "Sharpness",
    "No PC de desenvolvimento o JOGAR usa o build do Dono (build-dono) e não precisa disto. PREPARAR é para uma cópia nova: acha o jogo no RPCS3 ou nos .pkg, confere a licença, decripta o EBOOT e monta o jogo na sua máquina (tradução do código + compilação: 30 a 60 min na 1ª vez).":
        "On the development PC, PLAY uses Dono's build (build-dono) and does not need this. PREPARE is for a new copy: it finds the game in RPCS3 or in the .pkg files, checks the license, decrypts the EBOOT and builds the game on your PC (code translation + compile: 30 to 60 min the first time).",
    "No jogo · F3 menu do port · F9 fps": "In game · F3 port menu · F9 fps",
    "Não achei o exe do jogo. Clique em PREPARAR O JOGO.": "Game exe not found. Click PREPARE THE GAME.",
    "Não consegui salvar as configurações.": "Could not save the settings.",
    "Não deu para abrir o jogo": "Could not open the game",
    "O cache de shaders do build do Dono é cuidado pelos agentes (build-dono\shadercache); nada foi apagado.":
        "The shader cache of Dono's build is maintained by the agents (build-dono\shadercache); nothing was deleted.",
    "O idioma do jogo vale na próxima partida (o jogo usa o idioma do sistema, se tiver esse texto). O do launcher troca na hora.":
        "The game language applies from the next session (the game uses the system language if it has that text). The launcher language changes right away.",
    "O jogo está aberto.": "The game is open.",
    "O jogo fechou com erro (código {c}). Veja user\logs\last_run.log.": "The game closed with an error (code {c}). See user\logs\last_run.log.",
    "O jogo fechou. Log: user\logs\last_run.log": "The game closed. Log: user\logs\last_run.log",
    "O jogo já está aberto (ou esperando a vaga).": "The game is already open (or waiting for the slot).",
    "O online do Karting ainda é só local (servidor de teste na própria máquina); os servidores da Sony estão fechados. Quando o modo online estiver pronto, ele aparece aqui.":
        "Karting online is still local only (test server on this machine); Sony's servers are closed. When online mode is ready, it shows up here.",
    "O volume vale na próxima partida; no jogo, o menu F3 também muda o volume.":
        "Volume applies from the next session; in game, the F3 menu also changes the volume.",
    "OPÇÕES": "OPTIONS", "PREPARAR": "PREPARE", "Partida": "Session", "Português (Brasil)": "Portuguese (Brazil)",
    "Preparar": "Prepare", "Pronto para jogar (build do Dono).": "Ready to play (Dono's build).",
    "Pronto: o JOGAR usa o build do Dono.": "Ready: PLAY uses Dono's build.", "Resolução interna": "Internal resolution",
    "SAIR": "EXIT", "Salvar": "Save", "Salvo.": "Saved.", "Sem borda": "Borderless", "Som": "Sound",
    "Superior direito": "Top right", "Superior esquerdo": "Top left", "Só no título da janela": "Window title only",
    "Tela cheia": "Fullscreen", "Tempo máximo da partida (min)": "Maximum session time (min)", "Volume (%)": "Volume (%)",
    "ainda não": "not yet", "ainda não neste build": "not in this build yet", "Áudio": "Audio", "‹ VOLTAR": "‹ BACK",
    "Resolução interna e filtro: mais alto = mais nítido, exige uma placa de vídeo mais forte. 720p (1x) é o que os testes do port usam; 1440p e 4K ainda foram pouco testados no Karting.":
        "Internal resolution and filter: higher = sharper, needs a stronger graphics card. 720p (1x) is what the port's tests use; 1440p and 4K are still barely tested on Karting.",
    "Mostrar fps: o contador também aparece no título da janela. No jogo, F9 liga e desliga o painel e F3 abre o menu do port (as mudanças de lá também ficam salvas aqui).":
        "Show fps: the counter also appears in the window title. In game, F9 toggles the panel and F3 opens the port menu (changes made there are saved here too).",
    "As chaves de desempenho do build atual (as mesmas do jogar_dono.ps1) vão sempre junto; veja a lista em Avançado.":
        "The current build's performance keys (the same as jogar_dono.ps1) are always sent along; see the list in Advanced.",
    "Mostrar os filmes de abertura (padrão: pular)": "Show the opening movies (default: skip)",
    "Começar com save limpo na próxima partida (o save atual é guardado)": "Start with a clean save next session (the current save is kept)",
    "Abrir a pasta do port": "Open the port folder", "Abrir o port_settings.ini": "Open port_settings.ini",
})

from nucleo.report_form import EN_FORM
EN.update(EN_FORM)
EN.update({
    "Apelido": "Nickname", "Atualizar": "Update", "Relatar": "Report", "Relatar problema": "Report a problem",
    "Hospedar neste PC": "Host on this PC", "Jogar em rede local": "Play on a local network",
    "IP do amigo": "Friend's IP", "Meu IP": "My IP", "Não encontrado": "Not found",
    "Use um IP da rede local ou do Radmin.": "Enter a local or Radmin IP.",
    "Para receber amigos, ative a hospedagem e compartilhe seu IP do Radmin. Para entrar, desative a hospedagem e informe o IP do amigo. Para jogar offline, deixe o IP vazio e a hospedagem desligada.":
        "To host, enable hosting and share your Radmin IP. To join, turn hosting off and enter your friend's IP. To play offline, leave the IP blank and hosting off.",
    "As opções de desempenho ficam em Avançado.": "See Advanced for performance settings.",
    "Escolha a sua cópia do jogo no RPCS3 ou em arquivos PKG. O launcher confere a licença e monta o jogo neste PC. A primeira montagem leva de 30 a 60 minutos.":
        "Select your copy of the game in RPCS3 or PKG files. The launcher checks your license and builds the game on this PC. The first build takes 30 to 60 minutes.",
    "Escolha uma categoria e descreva o que aconteceu. O arquivo fica no seu PC. Nenhum dado é enviado.":
        "Choose a category and describe what happened. The file stays on this PC. No data is sent.",
    "Salvar relato": "Save report", "0 (mudo)": "0 (muted)",
    "Instalar a atualização?": "Install update?", "Reabra o launcher.": "Restart the launcher.",
    "Prepare o jogo novamente.": "Prepare the game again.",
    "As atualizações assinadas ainda não estão disponíveis nesta versão.": "Signed updates are not available in this version yet.",
    "Não foi possível consultar as atualizações.": "Could not check for updates.",
    "Não foi possível confirmar a assinatura da atualização.": "Could not verify the update signature.",
    "Assistente": "Setup", "Primeiros passos": "Getting started",
    "De onde vem sua cópia do jogo?": "Where is your copy of the game?",
    "Pasta do RPCS3": "RPCS3 folder", "Arquivos PKG": "PKG files",
    "Procurar automaticamente": "Search automatically",
    "Escolha a origem do jogo e depois selecione sua licença RAP na tela Preparar.": "Select your game source, then choose your RAP license on the Prepare screen.",
})

EN.update({"Na corrida": "During a race", "Itens e efeitos": "Items and effects",
           "Atualização 1.20 do jogo": "Game update 1.20",
           "Este pacote não inclui o servidor para hospedar partidas.": "This package does not include the server needed to host games."})

EN.update({
    "Botões de": "Buttons for", "Controle": "Controller", "Teclado": "Keyboard",
    "FUNÇÃO NO JOGO": "IN-GAME ACTION", "Exibir": "View", "BOTÃO": "BUTTON", "TECLA": "KEY", "Acelerar": "Accelerate",
    "Direcional": "D-pad", "Pausa": "Pause", "Nenhum controle detectado.": "No controller detected.",
    "aperte a tecla…": "press a key…", "aperte o botão…": "press a button…",
    "Aperte o botão novo (ou a tecla, no Teclado). Esc ou clicar de novo na linha cancela.":
        "Press the new button or key. Press Esc or click the row again to cancel.",
    "Clique numa linha e aperte a tecla nova.": "Click a row and press the new key.",
    "Clique numa linha e aperte o botão novo no controle. Se o botão já tinha outra função, as duas trocam de lugar.":
        "Click a row and press the new controller button. If the button is already assigned, the two actions swap.",
})
for arrow in "↑↓←→":
    EN["Analógico dir. " + arrow] = "Right stick " + arrow
    EN["Analógico esq. " + arrow] = "Left stick " + arrow
EN.update({"Quadros por segundo": "Frames per second", "30 (igual ao PS3)": "30 (same as PS3)", "60 (travado em 60)": "60 (locked at 60)",
           "Quadros por segundo: é um teto. Num PC mais fraco o jogo pode ficar abaixo dele.":
               "Frames per second: this is a cap. On a slower PC the game may run below it."})

# T-537: por que o amigo ainda nao apareceu (porque.py e salas_ui.py)
EN.update({
    "A sala não abriu neste PC. Feche o jogo, confira se não há outra partida online aberta aqui e crie a sala de novo.":
        "The room did not open on this PC. Close the game, check that no other online game is running here and create the room again.",
    "Seu jogo ainda não chegou ao pod. Se ele está no tutorial, termine o tutorial: os amigos só se juntam no pod.":
        "Your game has not reached the pod yet. If it is in the tutorial, finish it first: friends can only meet in the pod.",
    "Ninguém chegou ao seu PC ainda. Confiram se os dois estão na mesma rede do Radmin e se o seu amigo vê a sua sala no ONLINE.":
        "Nobody has reached your PC yet. Check that you are both in the same Radmin network and that your friend can see your room in ONLINE.",
    "O Firewall do Windows está bloqueando o Python neste PC, e a sala precisa dele. Nas configurações do Firewall, permita o Python em redes públicas.":
        "Windows Firewall is blocking Python on this PC, and the room needs it. In the Firewall settings, allow Python on public networks.",
    "O Firewall do Windows ainda não liberou o Python em redes públicas neste PC, e a sala precisa dele. Se o Windows perguntar, permita.":
        "Windows Firewall has not allowed Python on public networks on this PC yet, and the room needs it. If Windows asks, allow it.",
    "{nome} achou a sua sala, mas o jogo dele ainda não falou com o seu PC. Se demorar, peça para ele fechar o jogo e entrar de novo.":
        "{nome} found your room, but their game has not contacted your PC yet. If it takes too long, ask them to close the game and join again.",
    "O jogo de {nome} está aberto, mas ainda não chegou ao pod. Se ele está no tutorial, precisa terminar primeiro.":
        "{nome}'s game is open but has not reached the pod yet. If it is in the tutorial, they must finish it first.",
    "{nome} pede para entrar, mas a conexão não completa. O mais provável é porta fechada neste PC: permita o Python no Firewall em redes públicas (UDP 50002 e 50003).":
        "{nome} is trying to join, but the connection does not complete. Most likely a closed port on this PC: allow Python in the Firewall on public networks (UDP 50002 and 50003).",
    "{nome} está no seu pod. Se um dos dois fechar o jogo e não conseguir voltar, fechem os dois e criem outra sala.": "{nome} is in your pod. If one of you closes the game and can't get back in, both of you close it and create another room.",
    "O PC do seu amigo não respondeu. Confiram se o jogo dele está aberto, se os dois estão na mesma rede do Radmin e se o Python está permitido no Firewall dele.":
        "Your friend's PC did not answer. Check that their game is open, that you are both in the same Radmin network and that Python is allowed in their Firewall.",
    "O jogo do seu amigo está aberto, mas ele ainda não está no pod. Se ele está no tutorial, precisa terminar primeiro. Você entra sozinho depois.":
        "Your friend's game is open, but they are not in the pod yet. If they are in the tutorial, they must finish it first. You will join automatically after that.",
    "O PC do seu amigo respondeu, mas a conexão do jogo não completa. O mais provável é porta fechada lá: o Python precisa estar permitido no Firewall dele em redes públicas (UDP 50002 e 50003).":
        "Your friend's PC answered, but the game connection does not complete. Most likely a closed port there: Python must be allowed in their Firewall on public networks (UDP 50002 and 50003).",
    "Vocês estão no mesmo pod. Se um dos dois fechar o jogo e não conseguir voltar, fechem os dois e criem outra sala.": "You are in the same pod. If one of you closes the game and can't get back in, both of you close it and create another room.",
    "Nenhuma sala ainda. O PC do seu último amigo não respondeu: o jogo dele está fechado, ele saiu da rede do Radmin ou o Python está bloqueado no Firewall dele.":
        "No rooms yet. Your last friend's PC did not answer: their game is closed, they left the Radmin network, or Python is blocked in their Firewall.",
    "O PC do seu último amigo responde, mas a sala dele não aparece aqui. Ele precisa abrir por ONLINE > Criar sala. Se já abriu, use Outras opções > Entrar por IP.":
        "Your last friend's PC answers, but their room does not show up here. They must open it with ONLINE > Create room. If they already did, use Other options > Join by IP.",
    "O PC do seu último amigo responde, mas com uma versão antiga do port, que não junta vocês no pod. Peça para ele atualizar.":
        "Your last friend's PC answers, but with an old version of the port that cannot bring you together in the pod. Ask them to update.",
})

# T-522: salas do online (salas_ui.py)
EN.update({
    "ONLINE": "ONLINE", "Online": "Online",
    "Radmin VPN ligado. O amigo precisa estar na mesma rede do Radmin.": "Radmin VPN is on. Your friend must be in the same Radmin network.",
    "Radmin VPN desligado. Ligue o Radmin e entre na mesma rede do seu amigo.":
        "Radmin VPN is off. Turn it on and join the same network as your friend.",
    "Seu apelido": "Your nickname",
    "Apelido: de 3 a 16 letras, números, - ou _, começando por letra.": "Nickname: 3 to 16 letters, numbers, - or _, starting with a letter.",
    "Seu apelido é igual ao de quem criou a sala. Troque o seu.": "Your nickname is the same as the host's. Change yours.",
    "Criar sala": "Create room", "Entrar por IP": "Join by IP",
    "Entrar na sala": "Join room", "Entrar": "Join", "Fechar": "Close",
    "Anfitrião": "Host", "Jogadores": "Players", "Versão": "Version", "Situação": "Status",
    "Jogar juntos no pod": "Play together in the pod", "Salas dos amigos": "Friends' rooms",
    "Outras opções": "Other options", "Menos opções": "Fewer options", "Criar sala Quick Play": "Create Quick Play room",
    "Quick Play": "Quick Play", "Pod": "Pod", "Onde": "Where", "Seu jogo é antigo": "Your game is outdated", "Troque para Experimental": "Switch to Experimental",
    "O canal Estável ainda não junta vocês no pod. Feche esta janela, troque para Experimental no alto do launcher e abra o ONLINE de novo.":
        "The Stable channel cannot bring you together in the pod yet. Close this window, switch to Experimental at the top of the launcher and open ONLINE again.",
    "Vocês se encontram no seu pod, e você escolhe a fase no computador. A sala aparece na lista dos seus amigos. Se o Windows perguntar pelo Python, permita também em redes públicas.":
        "You meet in your pod, and you pick the level on the pod computer. The room shows up in your friends' list. If Windows asks about Python, allow public networks too.",
    "Sem se encontrar no pod: cada um entra pelo computador do pod > Community > Quick Play, e a pista é a daqui.":
        "Without meeting in the pod: each of you goes in through the pod computer > Community > Quick Play, and the track is the one set here.",
    "O jogo deste PC ainda não sabe juntar vocês no pod. Atualize o port e prepare o jogo de novo. Até lá, use o Quick Play em Outras opções.":
        "The game on this PC cannot bring you together in the pod yet. Update the port and prepare the game again. Until then, use Quick Play in Other options.",
    "No jogo: espere no seu pod. Quando o seu amigo aparecer, vá ao computador > Story e escolha a fase. Ele vai junto. A sala espera 10 minutos; se ele demorar mais, feche o jogo e crie outra. Depois da corrida, só você escolhe: Replay repete a fase com os dois, e Return to Pod volta com ele ao pod.":
        "In the game: wait in your pod. When your friend shows up, go to the computer > Story and pick the level. Your friend comes along. The room waits 10 minutes; if your friend takes longer, close the game and create another one. After the race, only you choose: Replay runs the level again for both of you, and Return to Pod takes you both back.",
    "Não deu para copiar seu save antes de abrir o jogo.": "Could not back up your save before opening the game.",
    "No jogo: espere no seu pod, sem abrir o computador. Você passa sozinho para o pod do seu amigo, e quem escolhe a fase é ele.":
        "In the game: wait in your pod and leave the computer closed. You move to your friend's pod by yourself, and your friend picks the level.",
    "Karts do computador": "Computer karts",
    "A corrida fecha 30 segundos depois do primeiro kart a chegar, mesmo se for do computador.":
        "The race closes 30 seconds after the first kart finishes, even a computer one.",
    "Pista": "Track",
    "Sorteada": "Random",
    "Nenhum": "None",
    "Vale para a primeira corrida. As seguintes saem da votação no fim de cada corrida.":
        "For the first race. The next ones come from the vote after each race.",
    "Nível": "Level",
    "Fácil": "Easy",
    "Normal": "Normal",
    "Difícil": "Hard",
    "Muito difícil": "Very hard",
    "Para criar sala, ligue o Radmin VPN e abra esta janela de novo.": "To create a room, turn on Radmin VPN and open this window again.",
    "Só se a sala não aparecer na lista: digite o IP de quem criou a sala.": "Only if the room is not in the list: type the host's IP.",
    "Procurando salas…": "Looking for rooms…",
    "Nenhuma sala ainda. Peça para o amigo clicar em ONLINE > Criar sala. Se o Windows perguntar sobre a rede, permita o acesso.":
        "No rooms yet. Ask your friend to click ONLINE > Create room. If Windows asks about the network, allow access.",
    "Clique numa sala para escolher.": "Click a room to select it.",
    "Essa corrida já largou. Espere a sala abrir de novo.": "That race has already started. Wait for the room to open again.",
    "Essa sala está cheia.": "That room is full.",
    "No jogo: computador do pod > Community > Quick Play. Entrem juntos: a corrida larga 15 segundos depois que os dois estiverem prontos.":
        "In the game: pod computer > Community > Quick Play. Go in together: the race starts 15 seconds after both of you are ready.",
    "Aberta": "Open", "Abrindo": "Opening", "Já largou": "Race started", "Cheia": "Full",
    "Outra versão: atualizem": "Other version: update",
    "Para jogar com amigos, use ONLINE no menu inicial: a sala aparece sozinha, sem digitar IP.":
        "To play with friends, use ONLINE in the main menu: the room shows up by itself, no IP to type.",
    "Sem usar as salas": "Without rooms",
})

# T-467: aviso de versoes diferentes no online (online_versao.py)
EN.update({
    "Conferindo a versão do seu amigo…": "Checking your friend's version…",
    "Versões diferentes": "Different versions", "Jogar mesmo assim?": "Play anyway?",
    "Seu amigo ainda não abriu a partida, ou o IP dele está errado. Peça para ele abrir o jogo primeiro.":
        "Your friend has not opened the game yet, or the IP is wrong. Ask them to open the game first.",
    "Seu amigo usa uma versão mais antiga do port. Se algo der errado na corrida, atualizem os dois.":
        "Your friend has an older version of the port. If something goes wrong in the race, both of you should update.",
    "Seu amigo usa a versão {dele} e você usa a {minha}. Elas não funcionam juntas no online. Atualizem os dois para a mesma versão.":
        "Your friend has version {dele} and you have {minha}. They do not work together online. Both of you should update to the same version.",
    "Seu amigo usa a versão {dele} e você usa a {minha}. Dá para jogar assim.":
        "Your friend has version {dele} and you have {minha}. You can still play.",
    "{nome} usa a versão {dele} e você usa a {minha}. Elas não funcionam juntas no online. Atualizem os dois para a mesma versão.":
        "{nome} has version {dele} and you have {minha}. They do not work together online. Both of you should update to the same version.",
    "{nome} usa a versão {dele} e você usa a {minha}. Dá para jogar assim.":
        "{nome} has version {dele} and you have {minha}. You can still play.",
})
