"""T-1001: Windows Defender exclusion check

Part of the launcher core that runs INSIDE the port's diag module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from diag.py, and test patches on diag.X keep working. Do not import this file."""

def _norm_path(p):
    return str(p).replace("/", "\\").lower().rstrip("\\")


def _defender_ours(res, keep):
    """Uma entrada de Resources do Defender ('file:_C:\\x\\y.exe', 'containerfile:_...') e do port: o caminho comeca numa
    pasta de `keep` (o caminho inteiro, nunca um pedaco: issue #35, game_dir 'E:\\' virava 'e:' e casava com 'file:' de
    toda detecção) ou tem um nome do port (PORT_WORDS). Pasta de `keep` que e a raiz de uma unidade (ISO montada) so
    vale dentro do PS3_GAME/PS3_UPDATE dela: o resto da unidade pode ser coisa pessoal."""
    m = re.match(r"^[a-z]*file:_(.*)$", res.strip(), re.I)
    path = _norm_path(m.group(1) if m else res)
    if any(w in path for w in PORT_WORDS):
        return True
    for k in keep:
        if not k:
            continue
        base = _norm_path(k)
        if not base:
            continue
        roots = [base + "\\ps3_game", base + "\\ps3_update"] if re.fullmatch(r"[a-z]:", base) else [base]
        if any(path == r or path.startswith(r + "\\") for r in roots):
            return True
    return False


def defender(run=None, timeout=20, keep=()):
    """Estado do Windows Defender e as detecções dos últimos 30 dias (sem admin; se não der, diz por quê).
    PRIVACIDADE: só entram as detecções em arquivos do port (pastas em `keep` ou nomes de PORT_WORDS); as outras do PC
    (outros programas, cache do navegador) viram só uma contagem."""
    if os.name != "nt" and run is None:
        return ["Defender: (não é Windows)"]
    run = run or (lambda cmd: subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8",
                                             errors="replace", **core.HIDDEN_CMD))
    ps = ("$ErrorActionPreference='Stop'; try { $s = Get-MpComputerStatus; "
          "'status: antivirus=' + $s.AntivirusEnabled + ' realtime=' + $s.RealTimeProtectionEnabled + "
          "' signatures=' + $s.AntivirusSignatureLastUpdated.ToString('yyyy-MM-dd') } catch { 'status: ? ' + $_.Exception.Message }; "
          "try { $n = @{}; Get-MpThreat | ForEach-Object { $n[[string]$_.ThreatID] = $_.ThreatName }; "
          "Get-MpThreatDetection | Where-Object { $_.InitialDetectionTime -gt (Get-Date).AddDays(-30) } | "
          "Sort-Object InitialDetectionTime -Descending | Select-Object -First 15 | ForEach-Object { "
          "'detection: ' + $_.InitialDetectionTime.ToString('yyyy-MM-dd HH:mm') + ' | ' + $n[[string]$_.ThreatID] + "
          "' | action_ok=' + $_.ActionSuccess + ' | ' + (($_.Resources | Select-Object -First 50) -join ' ; ') } } "
          "catch { 'detections: ? ' + $_.Exception.Message }")
    try:
        r = run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps])
        lines = [l.strip() for l in (r.stdout or "").splitlines() if l.strip()]
    except (OSError, subprocess.SubprocessError) as e:
        return [f"Defender: ? ({type(e).__name__})"]
    det = [l for l in lines if l.startswith("detection:")]
    ours = lambda r: _defender_ours(r, keep)
    mine = []
    for l in det:                                        # a mesma detecção pode citar vários arquivos: só os do port saem
        head, _sep, res = l.rpartition(" | ")
        keep_r = [r for r in res.split(" ; ") if ours(r)]
        if keep_r:
            others = len(res.split(" ; ")) - len(keep_r)
            mine.append(f"{head} | {' ; '.join(keep_r)}" + (f" ; (+{others} other file(s), not listed)" if others else ""))
    lines = [l for l in lines if not l.startswith("detection:")] + mine
    if len(det) > len(mine):
        lines.append(f"detections outside the port folders (30 days): {len(det) - len(mine)} (not listed)")
    if not det and not any(l.startswith("detections: ?") for l in lines):
        lines.append("detections (30 days): none")
    return ["Defender " + l[:2000] for l in lines[:20]]       # caminho cortado ao meio não seria reconhecido na anonimização
