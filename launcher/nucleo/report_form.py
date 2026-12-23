"""T-966 (R1): o formulário curto do Relatar problema. Um tipo, duas ou três perguntas de escolher e um campo livre. Os
textos são em português e passam por t(); o relatório sai sempre em inglês (a issue é pública e quem lê é quem conserta).
Ficar sem responder é sempre permitido."""

# (id, rótulo, [(id da pergunta, pergunta, [respostas])])
TYPES = (
    ("engasgo", "Engasgos ou fps baixo", (
        ("onde", "Onde acontece?", ("Nos menus", "Na luta", "Nas telas de carregamento", "Em todo lugar")),
        ("ritmo", "Como é?", ("O tempo todo", "Um tranco que se repete a cada 1 ou 2 segundos", "De vez em quando",
                              "Só no começo da partida")),
        ("vrr", "G-SYNC ou FreeSync (VRR) está ligado?", ("Sim", "Não", "Não sei")))),
    ("imagem", "Imagem errada", (
        ("oque", "O que aparece errado?", ("Um personagem", "O cenário", "Menus ou textos", "Golpes e efeitos",
                                          "A tela inteira (preta, branca ou piscando)")),
        ("freq", "Acontece sempre?", ("Sempre, no mesmo lugar", "Às vezes", "Só uma vez")))),
    ("online", "Partida online", (
        ("oque", "O que falha?", ("Não acho a sala", "Acho a sala, mas não consigo entrar", "A partida cai no meio",
                                 "Atraso, ou personagens pulando de lugar")),
        ("rede", "Como vocês se conectam?", ("Mesma casa (mesma rede)", "Programa de rede virtual (VPN)",
                                           "Pela internet, sem outro programa")))),
    ("controle", "Controle ou teclado", (
        ("qual", "Qual deles?", ("Teclado", "Controle do Xbox", "Controle do PS4 (DualShock 4)",
                                 "Controle do PS5 (DualSense)", "Outro controle")),
        ("liga", "Como está ligado?", ("Cabo USB", "Bluetooth, sem cabo", "Receptor sem fio")),
        ("oque", "O que acontece?", ("Não funciona", "Os botões estão trocados", "Demora a responder",
                                    "Para de funcionar no meio")))),
    ("fecha", "O jogo fecha ou trava", (
        ("quando", "Quando?", ("Ao abrir o jogo", "Carregando", "Na luta", "Nos menus")),
        ("oque", "O que aconteceu?", ("A janela fechou sozinha", "A imagem congelou", "A tela ficou preta",
                                     "Apareceu uma mensagem de erro", "O PC inteiro travou ou reiniciou")))),
    ("preparo", "Preparar ou atualizar", (
        ("etapa", "Em qual parte?", ("Achar o jogo", "Atualização 1.12 do jogo", "Instalar os programas", "Montar o jogo",
                                    "Gráficos do jogo (shaders)", "Atualizar o launcher")),
        ("copia", "Qual é a sua cópia do jogo?", ("Disco (pasta ou ISO)", "Cópia digital (PKG)")))),
    ("outro", "Outra coisa", ()),
)
BY_ID = {tid: (label, qs) for tid, label, qs in TYPES}
TEXT_MAX = 4000


def _en(text):
    import i18n                                       # aqui dentro: o i18n importa este módulo
    return i18n.EN.get(text, text)


def type_en(tid):
    return _en(BY_ID[tid][0]) if tid in BY_ID else ""


def report_lines(tid, answers, text):
    """O relato em inglês (as palavras da pessoa ficam como ela escreveu). answers = {id da pergunta: resposta em PT}."""
    out = [f"Type: {type_en(tid) or '(not chosen)'}"]
    for qid, q, opts in BY_ID.get(tid, ("", ()))[1]:
        a = (answers or {}).get(qid)
        out.append(f"{_en(q)} {_en(a) if a in opts else '(no answer)'}")
    text = (text or "").strip()[:TEXT_MAX]
    # '> ': uma linha escrita pela pessoa nunca se confunde com uma linha do relatório (GPU:, CPU:...)
    return out + ["In the person's words:"] + (["> " + ln for ln in text.splitlines()] or ["(nothing written)"])


def issue_title(tid, text, problem="", anon=lambda s: s):
    """anon troca os nomes ANTES do corte: um apelido cortado ao meio não seria reconhecido."""
    text, problem = anon(text or ""), anon(problem or "")
    first = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "") or (problem or "").split("\n")[0].strip()
    return ": ".join(x for x in (type_en(tid), first[:80]) if x) or "Problem report"


EN_FORM = {
    "Engasgos ou fps baixo": "Stutter or low fps", "Onde acontece?": "Where does it happen?", "Nos menus": "In the menus",
    "Na luta": "In a fight", "Nas telas de carregamento": "On the loading screens", "Em todo lugar": "Everywhere",
    "Como é?": "What is it like?", "O tempo todo": "All the time",
    "Um tranco que se repete a cada 1 ou 2 segundos": "A hitch that repeats every 1 or 2 seconds",
    "De vez em quando": "Now and then", "Só no começo da partida": "Only at the start of the match",
    "G-SYNC ou FreeSync (VRR) está ligado?": "Is G-SYNC or FreeSync (VRR) on?",
    "Não sei": "I don't know",
    "Imagem errada": "Wrong picture", "O que aparece errado?": "What looks wrong?", "Um personagem": "A character",
    "O cenário": "The stage", "Menus ou textos": "Menus or text", "Golpes e efeitos": "Attacks and effects",
    "A tela inteira (preta, branca ou piscando)": "The whole screen (black, white or flickering)",
    "Acontece sempre?": "Does it always happen?", "Sempre, no mesmo lugar": "Always, in the same place",
    "Às vezes": "Sometimes", "Só uma vez": "Only once",
    "Partida online": "Online match", "O que falha?": "What fails?", "Não acho a sala": "I can't find the room",
    "Acho a sala, mas não consigo entrar": "I find the room but can't join", "A partida cai no meio": "The match drops halfway",
    "Atraso, ou personagens pulando de lugar": "Delay, or characters jumping around",
    "Como vocês se conectam?": "How are you connected?", "Mesma casa (mesma rede)": "Same house (same network)",
    "Programa de rede virtual (VPN)": "Virtual network program (VPN)",
    "Pela internet, sem outro programa": "Over the internet, with no other program",
    "Controle ou teclado": "Controller or keyboard", "Qual deles?": "Which one?",
    "Controle do Xbox": "Xbox controller", "Controle do PS4 (DualShock 4)": "PS4 controller (DualShock 4)",
    "Controle do PS5 (DualSense)": "PS5 controller (DualSense)",
    "Outro controle": "Another controller", "Como está ligado?": "How is it connected?", "Cabo USB": "USB cable",
    "Bluetooth, sem cabo": "Bluetooth, no cable", "Receptor sem fio": "Wireless receiver", "O que acontece?": "What happens?",
    "Não funciona": "It does not work", "Os botões estão trocados": "The buttons are swapped",
    "Demora a responder": "It responds late", "Para de funcionar no meio": "It stops working halfway",
    "O jogo fecha ou trava": "The game closes or freezes", "Quando?": "When?", "Ao abrir o jogo": "When opening the game",
    "Carregando": "While loading", "O que aconteceu?": "What happened?", "A janela fechou sozinha": "The window closed by itself",
    "A imagem congelou": "The picture froze", "A tela ficou preta": "The screen went black",
    "Apareceu uma mensagem de erro": "An error message appeared",
    "O PC inteiro travou ou reiniciou": "The whole PC froze or restarted",
    "Preparar ou atualizar": "Preparing or updating", "Em qual parte?": "In which part?", "Achar o jogo": "Finding the game",
    "Atualização 1.12 do jogo": "Game update 1.12", "Instalar os programas": "Installing the programs",
    "Atualizar o launcher": "Updating the launcher",
    "Qual é a sua cópia do jogo?": "Which copy of the game do you have?", "Disco (pasta ou ISO)": "Disc (folder or ISO)",
    "Cópia digital (PKG)": "Digital copy (PKG)", "Outra coisa": "Something else",
    # as telas (report_dialog.py)
    "Que problema você teve?": "What problem did you have?",
    "Escolha o que mais parece. Responda só o que souber: tudo é opcional.":
        "Pick the closest one. Answer only what you know: everything is optional.",
    "Conte com suas palavras (personagem, cenário, o que você fez antes):":
        "Tell us in your own words (character, stage, what you did before):",
    "Nada é enviado sozinho. Na próxima tela você vê tudo e tira o que não quiser mandar.":
        "Nothing is sent by itself. On the next screen you see everything and remove what you don't want to send.",
    "Continuar": "Continue", "Voltar": "Back", "(sem resposta)": "(no answer)",
    "Confira antes de criar o arquivo": "Check it before creating the file",
    "Clique num item para ler o que vai nele. Desmarque o que não quiser mandar.":
        "Click an item to read what is in it. Untick what you don't want to send.",
    "Juntando as informações do seu PC...": "Collecting the information from your PC...",
    "Criar o arquivo": "Create the file", "Sua descrição": "Your description", "Versão do port": "Port version",
    "O seu PC": "Your PC", "Opções do jogo e tela": "Game options and screen",
    "Arquivos que existem ou faltam": "Files found or missing", "Estado do launcher": "Launcher state",
    "Log: {nome}": "Log file: {nome}",
    "(texto longo: aqui aparecem o começo e o fim; no arquivo vai inteiro)":
        "(long text: the start and the end are shown here; the file has all of it)",
    "Ele tem só o que você deixou marcado. Seu nome de usuário, o nome do PC, o apelido do online, as pastas e os IPs foram "
    "trocados por marcadores. Nenhum arquivo do jogo vai junto.":
        "It only has what you left ticked. Your user name, PC name, online nickname, folders and IP addresses were replaced "
        "with placeholders. No game file is included.",
    "Os textos do relatório ficam em inglês, para qualquer pessoa do projeto entender.": "The report itself is in English, so anyone on the project can read it.",
    "A sua descrição vai sempre: para mudar, clique em Voltar.": "Your description is always included: to change it, click Back.",
    "A página do GitHub é pública: qualquer pessoa pode ler e baixar o que você anexar. É preciso ter conta lá (grátis).":
        "The GitHub page is public: anyone can read and download what you attach. You need an account there (free).",
    "Relatar": "Report",
    "Foto do jogo na hora marcada": "Picture of the marked moment",
    "Esta é a foto que você pediu no menu F3. Ela só vai se você marcar o item.": "This is the picture you asked for in the F3 menu. It is only included if you tick this item.",
    "No online, o apelido dos jogadores pode aparecer nela.": "In online matches, the players' nicknames may show in it.",
    "Não consegui mostrar a foto, então ela não vai.": "I could not show the picture, so it is not included.",
    "Tempos de quadro: resumo": "Frame times: summary",
    "Tempos de quadro: últimos 2 minutos": "Frame times: last 2 minutes",
    "Não consegui abrir o navegador. Abra esta página você mesmo: {url}":
        "Could not open the browser. Open this page yourself: {url}",
    "Na última partida o jogo não fechou normalmente. Quer relatar o problema? Você confere tudo antes, e nada é enviado "
    "sozinho.":
        "The game did not close normally last time. Do you want to report the problem? You check everything first, and "
        "nothing is sent by itself.",
    "Na última partida o jogo parou com um erro. Quer relatar o problema? Você confere tudo antes, e nada é enviado sozinho.":
        "The game stopped with an error last time. Do you want to report the problem? You check everything first, and "
        "nothing is sent by itself.",
}
