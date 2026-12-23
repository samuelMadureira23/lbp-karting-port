# ab_jogo.ps1 (T-273) -- A/B do Wwise dentro do jogo: mesma rota (pista), um run por configuracao, peso por job de SPU
# (PORT_SPU_WEIGHT) gravado em versoes para o tools/wwise/ab_peso.py. Mudo e janela atras (padrao do run.ps1).
#   powershell -File tools\wwise\ab_jogo.ps1 -Agent lbpk-fable-wwise [-Modos base,fast,tipado,nativo] [-Seconds 110] [-Logica]
# Saida: work\runs\t273\<rodada>-<modo>\snap_*.tsv e work\runs\<agente>-<rodada>-<modo>.*; no fim imprime o lado a lado.
param([string]$Agent = "lbpk-fable-wwise", [string]$Build = "", [string]$Modos = "base,fast,tipado,nativo",
      [int]$Seconds = 110, [string]$Rodada = "ab1", [switch]$Logica)
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Set-Location $root
if (-not $env:PS3_EDAT_CACHE_DIR) { $env:PS3_EDAT_CACHE_DIR = "$root\work\edat_cache" }   # sem isto o EDAT nao abre e o jogo sai em BROKEN_EXIT_HDDGAME
$chaves = @{
    base   = @{}
    fast   = @{ SPU_WWISE_FAST = "1" }
    tipado = @{ SPU_WWISE_FAST = "1"; SPU_WWISE_TYPED_JOB = "1" }
    nativo = @{ SPU_WWISE_FAST = "1"; SPU_WWISE_TYPED_JOB = "1"; SPU_WWISE_NATIVE = "1" }
}
$todas = "SPU_WWISE_FAST", "SPU_WWISE_TYPED_JOB", "SPU_WWISE_NATIVE", "SPU_WWISE_TYPED", "SPU_WWISE_TYPED_SKIP"
$pares = @()
foreach ($m in $Modos.Split(",")) {
    if (-not $chaves.ContainsKey($m)) { "modo desconhecido: $m"; exit 2 }
    $tag = "$Agent-$Rodada-$m"
    $pasta = "$root\work\runs\t273\$Rodada-$m"
    if (Test-Path $pasta) { Remove-Item "$pasta\snap_*.tsv" -ErrorAction SilentlyContinue }
    New-Item -ItemType Directory -Force $pasta | Out-Null
    $tsv = "$root\work\runs\$tag.spu_weight.tsv"
    Remove-Item $tsv -ErrorAction SilentlyContinue
    foreach ($k in $todas) { Remove-Item "Env:$k" -ErrorAction SilentlyContinue }
    foreach ($k in $chaves[$m].Keys) { Set-Item "Env:$k" $chaves[$m][$k] }
    $env:PORT_SPU_WEIGHT = $tsv
    $g = Start-Process python -ArgumentList "scripts\spu_weight_janela.py", "grava", "--espera-s", "10800", "`"$tsv`"", "`"$pasta`"" -NoNewWindow -PassThru `
        -RedirectStandardOutput "$pasta\grava.log" -RedirectStandardError "$pasta\grava.err"
    $a = @("-I", "tools\run_with_rif.py", $root, "work\runs\$tag.runner.txt", "-Agent", $Agent, "-Seconds", "$($Seconds + 60)", "-Tag", $tag,
           "-Rota", "pista", "-PularFilmes", "-AfterSec", "$Seconds")   # -AfterSec: a rota fecha o jogo na largada; segue $Seconds de corrida
    if ($Build) { $a += @("-Build", $Build) }
    if ($Logica) { $a += "-Logica" }
    & python @a *> "$root\work\runs\$tag.console.log"
    $g | Wait-Process -Timeout 60 -ErrorAction SilentlyContinue
    $res = Select-String -Path "work\runs\$tag.runner.txt" -Pattern "^RESULT" | Select-Object -Last 1
    $cont = Select-String -Path "work\runs\$tag.err.log", "work\runs\$tag.out.log" -Pattern "^\[typed\]|^\[akv\]|replaces the stock lift" -ErrorAction SilentlyContinue |
        Select-Object -Last 14 | ForEach-Object { $_.Line }
    "== ${m}: $($res.Line)"
    $cont
    $pares += "$m=work/runs/t273/$Rodada-$m"
}
foreach ($k in $todas) { Remove-Item "Env:$k" -ErrorAction SilentlyContinue }
Remove-Item Env:PORT_SPU_WEIGHT -ErrorAction SilentlyContinue
& python tools\wwise\ab_peso.py @pares
