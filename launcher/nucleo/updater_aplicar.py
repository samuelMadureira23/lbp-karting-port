"""T-1001: applying an update zip safely: target paths, recovery, same-content check, apply_zip.

Part of the launcher core that runs INSIDE the port's updater module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from updater.py, and test patches on updater.X keep working. Do not import this file."""

def _target(root, member, strip=True, kit=False):
    """Destino de um item do zip (sem a pasta do topo se strip); None = pular. ValueError = caminho ou tipo proibido."""
    raw = member.replace("\\", "/")
    p = PurePosixPath(raw)
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw) or ".." in p.parts:
        raise ValueError(f"caminho fora da pasta no pacote: {member!r}")
    parts = p.parts[1:] if strip else p.parts
    if not parts:
        return None
    for part in parts:                                # T-538: o que o Windows nao aceita (':', nome reservado, '.. ')
        why = pathnorm.bad_part(part)
        if why:
            raise ValueError(f"nome inválido no pacote ({why}): {member!r}")
    if kit:
        if len(parts) == 1:
            if raw.endswith("/") or parts[0] in RAIZ_PULAR:
                return None
            if parts[0] not in RAIZ_OK:
                raise ValueError(f"arquivo fora do kit no pacote: {member!r}")
        elif parts[0] not in PASTAS_OK:
            raise ValueError(f"pasta fora do kit no pacote: {member!r}")
        elif len(parts) >= 2 and f"{parts[0]}/{parts[1]}" in KIT_PULAR:
            return None
        if not raw.endswith("/") and PurePosixPath(parts[-1]).suffix.lower() in TIPOS_PROIBIDOS:
            raise ValueError(f"tipo de arquivo proibido no pacote: {member!r}")
    t = Path(root).joinpath(*parts)
    if os.path.commonpath([str(Path(root).resolve()), str(t.resolve())]) != str(Path(root).resolve()):
        raise ValueError(f"caminho fora da pasta no pacote: {member!r}")
    return t


STAGE_DIR = "user/atualizacao_novo"     # T-517: o zip extraido inteiro aqui antes de mexer no kit
BACKUP_DIR = "user/atualizacao_velho"   # os arquivos antigos que a troca substituiu (volta atras)
JOURNAL = "troca.json"                  # dentro de BACKUP_DIR: existe = troca em andamento
ROLLED_BACK = "A troca dos arquivos falhou no meio; voltei ao kit anterior e nada mudou. Feche o jogo e tente de novo."
ROLLBACK_FAIL = "A troca dos arquivos falhou e não consegui voltar tudo agora. Feche o launcher e abra de novo: ele termina a volta ao kit anterior."


REPLACE_TRIES, REPLACE_WAIT = 30, 0.3     # ~9 s: o antivirus segura um arquivo recem-escrito por alguns segundos (T-532)


def _replace(src, dst, tries=None, sleep=None):
    """os.replace com varias tentativas: antivirus e indexador seguram o arquivo por alguns ms ou segundos."""
    tries = tries or REPLACE_TRIES
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            (sleep or time.sleep)(REPLACE_WAIT)


def _rmdir_empty(root, dirs):
    for d in sorted(dirs, key=lambda x: -len(Path(x).parts)):
        try:
            (Path(root) / d).rmdir()
        except OSError:
            pass


def recover(root=core.ROOT):
    """T-517: uma troca que parou no meio (luz caiu, launcher fechado a forca) volta ao kit antigo. Sobras de uma
    extracao que nao chegou a trocar nada sao so apagadas. Devolve True se voltou alguma coisa."""
    root = Path(root)
    bdir, jpath = root / BACKUP_DIR, root / BACKUP_DIR / JOURNAL
    restored = False
    if jpath.is_file():
        try:
            j = json.loads(jpath.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            j = None
        if j is not None:
            for rel, had_old in j.get("files", []):
                dest, old = root / rel, bdir / rel
                if old.is_file():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    _replace(old, dest)
                    restored = True
                elif not had_old and dest.is_file():   # arquivo que so existe no kit novo
                    dest.unlink()
                    restored = True
            _rmdir_empty(root, j.get("dirs", []))
            jpath.unlink()
    shutil.rmtree(bdir, ignore_errors=True)
    shutil.rmtree(root / STAGE_DIR, ignore_errors=True)
    return restored


def _same_content(a, b, chunk=1 << 20):
    """T-631: True se os dois arquivos tem exatamente os mesmos bytes (tamanho primeiro, depois comparacao em blocos).
    Qualquer erro de leitura conta como diferente: na duvida o arquivo e trocado."""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x = fa.read(chunk)
                if x != fb.read(chunk):
                    return False
                if not x:
                    return True
    except OSError:
        return False


def apply_zip(zpath, root=core.ROOT, kit=False):
    """Aplica o zip por cima de root, sem a pasta do topo. T-517: atomico.
    1) confere TODOS os caminhos e se algum arquivo esta em uso, antes de escrever qualquer coisa;
    2) extrai tudo em user/atualizacao_novo e confere o tamanho de cada arquivo (o zipfile confere o CRC);
    3) troca arquivo a arquivo guardando o antigo em user/atualizacao_velho, com um diario (troca.json);
    4) se algo falhar na troca, volta tudo ao kit antigo. Disco cheio ou zip ruim no passo 2 nao mexe no kit.
    kit=True: so as pastas/arquivos do kit e nada do jogo. Devolve a lista de caminhos relativos escritos
    (T-631: so os que mudaram; arquivo de conteudo igual fica como esta, com a data antiga)."""
    root = Path(root)
    recover(root)                                    # sobra de uma tentativa anterior
    stage, bdir = root / STAGE_DIR, root / BACKUP_DIR
    with zipfile.ZipFile(zpath) as z:
        infos = z.infolist()
        strip = True if not kit else _top_folder([i.filename for i in infos]) is not None
        plan = [(i, _target(root, i.filename, strip=strip, kit=kit)) for i in infos]
        for info, dest in plan:                      # o pacote nunca escreve na area da propria troca
            if dest is not None and pathnorm.norm_key(dest.relative_to(root)).startswith("user/atualizacao_"):
                raise ValueError(f"caminho reservado no pacote: {info.filename!r}")
        names = [(str(dest.relative_to(root)).replace("\\", "/"), info.is_dir()) for info, dest in plan if dest is not None]
        clash = pathnorm.find_conflicts([n for n, d in names if not d], [n for n, d in names if d])
        if clash:                                    # T-538: dois itens no mesmo destino (maiusculas, ponto ou espaco no fim): recusa ANTES de extrair
            raise ValueError(f"o pacote tem dois itens para o mesmo destino no Windows: {clash[0]!r} e {clash[1]!r}")
        for attempt in range(REPLACE_TRIES):         # arquivo aberto (o jogo, o exe do atalho): nada e escrito
            busy = []                                # o antivirus segura por segundos um arquivo: espera um pouco antes de desistir
            for info, dest in plan:
                if dest is not None and not info.is_dir() and dest.is_file():
                    try:
                        if not os.access(dest, os.W_OK):     # T-674: atributo somente-leitura (zip/OneDrive/copia de midia)
                            os.chmod(dest, stat.S_IREAD | stat.S_IWRITE)   # nao e 'em uso': tira o atributo e segue
                        open(dest, "r+b").close()
                    except PermissionError:
                        busy.append(str(dest.relative_to(root)))
            if not busy:
                break
            if attempt < REPLACE_TRIES - 1:
                time.sleep(REPLACE_WAIT)
        if busy:
            raise CheckError(M_BUSY, "em uso: " + ", ".join(busy[:3]) + (" ..." if len(busy) > 3 else ""))
        files, dirs = [], []                         # (info, destino, relativo)
        for info, dest in plan:
            if dest is None:
                continue
            rel = str(dest.relative_to(root)).replace("\\", "/")
            (dirs if info.is_dir() else files).append((info, dest, rel))
        try:                                         # 2) extrair a parte
            shutil.rmtree(stage, ignore_errors=True)
            for info, _dest, rel in files:
                tmp = stage / rel
                tmp.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
                if tmp.stat().st_size != info.file_size:
                    raise OSError(f"{rel}: extraído com tamanho errado")
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)
            raise
    # T-631: arquivo igual ao que ja esta no kit nao e regravado: mantem a data (o ninja so recompila o que mudou de
    # verdade) e nao entra no diario nem na lista devolvida (needs_rebuild olha so o que mudou)
    files = [(i, d, r) for i, d, r in files if not (d.is_file() and _same_content(stage / r, d))]
    # 3) trocar, com diario
    need = {d for _i, d, _r in dirs} | {dest.parent for _i, dest, _r in files}
    new_dirs = set()
    for d in need:                                   # pastas que o kit novo cria (somem na volta atras)
        while d != root and root in d.parents and not d.exists():
            new_dirs.add(str(d.relative_to(root)).replace("\\", "/"))
            d = d.parent
    new_dirs = sorted(new_dirs, key=lambda x: len(Path(x).parts))
    journal = {"files": [[rel, dest.is_file()] for _i, dest, rel in files], "dirs": new_dirs}
    bdir.mkdir(parents=True, exist_ok=True)
    jpath = bdir / JOURNAL
    core.atomic_write(jpath, json.dumps(journal))
    written = []
    try:
        for d in new_dirs:
            (root / d).mkdir(parents=True, exist_ok=True)
        for _info, dest, rel in files:
            if dest.is_file():
                (bdir / rel).parent.mkdir(parents=True, exist_ok=True)
                _replace(dest, bdir / rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            _replace(stage / rel, dest)
            written.append(rel)
    except BaseException as e:
        try:
            recover(root)
        except OSError as e2:                       # nao deu para voltar: o diario fica e o launcher tenta ao abrir
            raise CheckError(ROLLBACK_FAIL, f"{type(e).__name__}: {e} / {type(e2).__name__}: {e2}") from e
        if isinstance(e, OSError):
            raise CheckError(ROLLED_BACK, f"{type(e).__name__}: {e}") from e
        raise
    jpath.unlink()                                   # o ponto sem volta: o kit novo esta inteiro
    shutil.rmtree(bdir, ignore_errors=True)
    shutil.rmtree(stage, ignore_errors=True)
    return written
