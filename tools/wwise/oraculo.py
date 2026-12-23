#!/usr/bin/env python3
"""oraculo.py (T-273) -- apoio de teste das folhas nativas do Vorbis do Wwise: capturas SPUREP01 sinteticas
e o interpretador de referencia do PS3Descomp (tools/difftest_spu/spu_ref.cpp, escrito da ISA, sem os helpers do port).

O spu_ref usado aqui e uma COPIA do original com duas saidas a mais (so observacao, a execucao e a mesma):
  --gpr-final <arq>   os 128 registradores finais
  --perfil <arq>      passos por pc (tsv "pc<TAB>passos")
A prova final com capturas reais roda tambem pelo run.py original, sem a copia.
"""
import os
import shutil
import struct
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PS3D = r"D:\PS3Descomp"
REF_SRC = os.path.join(PS3D, "tools", "difftest_spu", "spu_ref.cpp")
TABELAS = os.path.join(PS3D, "work", "spu_oraculo", "tabelas_est.txt")
BUILD = os.path.join(RAIZ, "work", "spu_oraculo", "wwise", "build")
LS_SIZE = 0x40000
JOB_BIN = os.path.join(RAIZ, "work", "spu", "jobs", "job_6aff.bin")
FP = 0x6AFF0CB1AB0BB036


def _clangpp():
    for c in (shutil.which("clang++"), r"C:\Program Files\LLVM\bin\clang++.exe"):
        if c and os.path.exists(c):
            return c
    sys.exit("sem clang++")


def ref_exe():
    """Compila a copia do spu_ref com --gpr-final e --perfil."""
    os.makedirs(BUILD, exist_ok=True)
    exe = os.path.join(BUILD, "spu_ref_w.exe")
    if os.path.exists(exe) and os.path.getmtime(exe) >= max(os.path.getmtime(REF_SRC), os.path.getmtime(__file__)):
        return exe
    s = open(REF_SRC, encoding="utf-8").read()

    def troca(velho, novo):
        nonlocal s
        if s.count(velho) != 1:
            sys.exit("spu_ref.cpp mudou: ancora %r aparece %d vezes" % (velho[:50], s.count(velho)))
        s = s.replace(velho, novo, 1)

    troca('else if (s == "--ls-final") dump = val();',
          'else if (s == "--ls-final") dump = val();\n        else if (s == "--gpr-final") gdump = val();\n'
          '        else if (s == "--perfil") pdump = val();\n'
          '        else if (s == "--corta-pc") g_cut_pc = (u32)std::strtoul(val(), nullptr, 16);\n'
          '        else if (s == "--corta-pref") g_cut_pref = val();\n'
          '        else if (s == "--corta-max") g_cut_max = std::atoi(val());\n'
          '        else if (s == "--corta-passo") g_cut_stride = std::atoi(val());\n'
          '        else if (s == "--corta-hdr") { const char* h = val(); for (int i = 0; i < 40; i++) { unsigned b = 0; '
          'std::sscanf(h + 2 * i, "%2x", &b); g_cut_hdr[i] = (unsigned char)b; } }')
    troca('void Machine::run(u64 max_steps, const std::vector<u32>& end_pcs) {',
          'static unsigned long long g_prof[LS_SIZE / 4];\nstatic bool g_prof_on;\n'
          'static u32 g_cut_pc; static const char* g_cut_pref; static int g_cut_max = 0, g_cut_stride = 1, g_cut_n, g_cut_seen;\n'
          'static unsigned char g_cut_hdr[40];\n'
          'void Machine::run(u64 max_steps, const std::vector<u32>& end_pcs) {')
    troca('int main(int argc, char** argv) {',
          'int main(int argc, char** argv) {\n    const char* gdump = nullptr; const char* pdump = nullptr;')
    troca('        steps++;\n        step();',
          '        steps++;\n        if (g_prof_on) g_prof[(pc & (LS_SIZE - 1)) >> 2]++;\n'
          '        if (g_cut_pref && pc == g_cut_pc && (g_cut_seen++ % g_cut_stride) == 0 && g_cut_n < g_cut_max) {\n'
          '            char p_[1024]; std::snprintf(p_, sizeof p_, "%s.%d", g_cut_pref, g_cut_n++);\n'
          '            FILE* f_ = std::fopen(p_, "wb");\n'
          '            if (f_) { std::fwrite(g_cut_hdr, 1, 40, f_); std::fwrite(r, 1, sizeof r, f_); std::fwrite(ls, 1, LS_SIZE, f_); std::fclose(f_); }\n'
          '        }\n        step();')
    troca('    m.run(max_steps, end_pcs);',
          '    g_prof_on = pdump != nullptr;\n    m.run(max_steps, end_pcs);\n'
          '    if (gdump) { FILE* f = std::fopen(gdump, "wb"); if (f) { std::fwrite(m.r, 1, sizeof m.r, f); std::fclose(f); } }\n'
          '    if (pdump) { FILE* f = std::fopen(pdump, "w"); if (f) { for (u32 i = 0; i < LS_SIZE / 4; i++) if (g_prof[i]) '
          'std::fprintf(f, "%05X\\t%llu\\n", i * 4, g_prof[i]); std::fclose(f); } }')
    src = os.path.join(BUILD, "spu_ref_w.cpp")
    open(src, "w", encoding="utf-8").write(s)
    subprocess.check_call([_clangpp(), "-std=c++17", "-O2", "-D_CRT_SECURE_NO_WARNINGS", src, "-o", exe])
    return exe


def captura_run(caminho, entrada, regs, ls, imagem=40, binario=32800):
    """Captura de 'run' sem eventos: comeca em `entrada` com `regs` {n: (w0,w1,w2,w3)} e a LS dada. Sem bloco de fim."""
    assert len(ls) == LS_SIZE
    g = bytearray(2048)
    for n, w in regs.items():
        if isinstance(w, int):
            w = (w, w, w, w)
        struct.pack_into("<4I", g, n * 16, *[x & 0xFFFFFFFF for x in w])
    h = b"SPUREP01" + struct.pack("<6IQ", 1, imagem, 0x80000000 | entrada, 2048, LS_SIZE, binario, FP)
    with open(caminho, "wb") as f:
        f.write(h)
        f.write(g)
        f.write(ls)


def roda_ref(captura, fim_pc, pasta=None, perfil=False, float_ieee=False, max_passos=None):
    """Roda a referencia ate um dos pcs de `fim_pc`. Devolve (ls_final, gpr_final (128 x 4 palavras), json, perfil|None)."""
    import json
    base = os.path.splitext(captura)[0]
    cmd = [ref_exe(), captura, "--tabelas", TABELAS, "--fim-pc", ",".join("%X" % p for p in fim_pc),
           "--ls-final", base + ".ref.ls", "--gpr-final", base + ".ref.gpr"]
    if perfil:
        cmd += ["--perfil", base + ".ref.prof"]
    if float_ieee:
        cmd += ["--float", "ieee"]
    if max_passos:
        cmd += ["--max-passos", str(max_passos)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    j = json.loads(r.stdout.strip().splitlines()[-1])
    ls = open(base + ".ref.ls", "rb").read()
    g = open(base + ".ref.gpr", "rb").read()
    gpr = [struct.unpack_from("<4I", g, i * 16) for i in range(128)]
    prof = None
    if perfil:
        prof = {}
        for l in open(base + ".ref.prof"):
            a, n = l.split()
            prof[int(a, 16)] = int(n)
    return ls, gpr, j, prof


def ls_do_job():
    ls = bytearray(LS_SIZE)
    b = open(JOB_BIN, "rb").read()
    ls[0:len(b)] = b
    return ls


def recorta(captura_job, pc, prefixo, maximo=8, passo=1, imagem=40, binario=32800):
    """Roda a referencia sobre uma captura de JOB e grava o estado (registradores + LS) em cada chegada a `pc`
    (entrada de funcao), como capturas de 'run' sem eventos: <prefixo>.0 .. <prefixo>.N-1. Devolve os arquivos.
    Serve para provar e medir UMA funcao com dados reais: a referencia roda dali ate o retorno (r0 da captura)."""
    import glob
    for f in glob.glob(prefixo + ".*"):
        os.remove(f)
    h = b"SPUREP01" + struct.pack("<6IQ", 1, imagem, 0x80000000 | pc, 2048, LS_SIZE, binario, FP)
    subprocess.run([ref_exe(), captura_job, "--tabelas", TABELAS, "--corta-pc", "%X" % pc, "--corta-pref", prefixo,
                    "--corta-max", str(maximo), "--corta-passo", str(passo), "--corta-hdr", h.hex()],
                   capture_output=True, text=True)
    return sorted(glob.glob(prefixo + ".*"), key=lambda x: int(x.rsplit(".", 1)[1]))


def le_run(captura):
    """(registradores [128 x 4 palavras], LS) de uma captura de 'run'."""
    b = open(captura, "rb").read()
    g = [struct.unpack_from("<4I", b, 40 + i * 16) for i in range(128)]
    return g, b[40 + 2048:40 + 2048 + LS_SIZE]
