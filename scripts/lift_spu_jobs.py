#!/usr/bin/env python3
"""lift_spu_jobs.py -- refaz o lift dos jobs SPURS do LBP Karting e o registro por impressao digital (T-075).

Os jobs SPURS do Karting nao sao ELFs no EBOOT: sao blobs que o jogo carrega dos proprios arquivos, e o unico lugar onde
os bytes existem e o dump do runtime (SPU_DUMP_MISS=<pasta> grava work/spujobs/spujob_<fp>_<tamanho>.bin). Para cada
job da tabela JOBS este script:
  1. confere o FNV-1a-64 do dump contra o fp (o mesmo de spu_workload_fingerprint, runtime/spu/spu_workload.c);
  2. embrulha o blob num ELF SPU minimo (tools/wrap_spu_elf.py, entrada 0, base 0: o job roda em LS 0);
  3. lifta com tools/spu_lifter.py --auto-functions --symbol-prefix <nome>_ [--code-end] -> work/spu/lifted/<nome>/;
  4. escreve work/spu/lifted/jobmods_register.c (spu_begin_image + <nome>_spu_recomp_register +
     spu_workload_register_img por fp), que o src/lbpk/CMakeLists.txt compila quando existe.
Tudo em work/ fica fora do git (codigo gerado do jogo, AGENTS 6); so este script e versionado.
Requer a trava LIFT (claim.py). Uso:
  python scripts/lift_spu_jobs.py [--ps3recomp src/ps3recomp] [--so job_6aff] [--saida work/spu/lifted_<eu>] [--confere]
--so: lifta so esses; o registro leva os escolhidos e os que ja tem lift em --saida (T-080: pasta com um job so).
--confere: so confere os fp e diz o que faria (nao escreve nada).
"""
import argparse, os, subprocess, sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# fp, tamanho, nome (prefixo de simbolo e pasta), image_id (unico; 10/11/22/23/901 tem tratamento especial no runtime),
# code_end (0 = o lifter decide; senao onde comeca a cauda de dados), nota.
JOBS = [
    (0x6AFF0CB1AB0BB036, 32800, "job_6aff", 40, 0x5708,
     "Wwise (cadeia Ak, descritor em G+0x600 = 0x015BAE00): recusado ~2400/s na corrida travada na NIS 'pular' (T-075). "
     "Codigo 0..0x5708; de 0x5710 em diante sao mascaras de shufb e tabelas."),
    # Os demais jobs vistos no Karting (dumps de 08/11, lbpk-fatal-t075b/c). Nenhum tem cauda de dados que o
    # --auto-functions confunda com codigo (report: unsupported vazio, funcoes antes do 1o .word).
    (0x9F1C0B4612031526, 7184, "job_9f1c", 41, 0,
     "carga da pista: com o 6AFF rodando, a cadeia para nele (2 M recusas em 100 s, t075a)"),
    (0x7B1DC918687F5672, 8848, "job_7b1d", 42, 0,
     "carga da pista: com 6AFF+9F1C rodando, a cadeia para nele (6,5 M recusas, t075b)"),
    (0x62B16C8389316BEC, 5136, "job_62b1", 43, 0, "visto na carga da pista (t075b, 4 recusas)"),
    (0x054414E2CCD626FF, 1040, "job_0544", 44, 0, "Wwise (T-076)"),
    (0x68F5248868D9EBE4, 3472, "job_68f5", 45, 0, "Wwise (T-077)"),
    (0x3858CF512429E6C2, 2192, "job_3858", 46, 0, "Wwise (T-078)"),
    (0x0F745070A8FACCC1, 18960, "job_0f74", 47, 0, "T-079 (<=4 por run)"),
    (0x64D9D14299A2B7AB, 272, "job_64d9", 48, 0, "Wwise notify (throw_event; T-057 rodava no interpretador)"),
    (0xBA1A4EDF05EF740F, 1936, "job_ba1a", 49, 0, "Wwise stream copy (T-057 rodava no interpretador)"),
    (0x95717AAABE5E876E, 2192, "job_9571", 50, 0, "computador do pod (T-080; <=4 recusas por run)"),
    (0xE557DC3BB8031540, 6032, "job_e557", 51, 0,
     "Wwise, cadeia Ak (T-075): com 6AFF+9F1C+7B1D+62B1 liftados a cadeia para nele na NIS (1,3 M recusas, t075D)"),
    (0xDC7C698B04684B7B, 16528, "job_dc7c", 52, 0,
     "Wwise, cadeia Ak (T-075): com +E557 liftado sobra este (~1000 recusas) e a main para no modo A na NIS (t075E)"),
    (0xEE4EF2990103F544, 3856, "job_ee4e", 53, 0,
     "visto na carga da GARDENGRIP com os 6 lifts (4 recusas, t075H)"),
]


def fnv1a64(b):
    h = 1469598103934665603
    for x in b:
        h = ((h ^ x) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ps3recomp", default=os.path.join(RAIZ, "src", "ps3recomp"), help="arvore com tools/ (padrao src/ps3recomp)")
    ap.add_argument("--dumps", default=os.path.join(RAIZ, "work", "spujobs"))
    ap.add_argument("--saida", default=os.path.join(RAIZ, "work", "spu", "lifted"))
    ap.add_argument("--so", default="", help="so estes nomes (virgula)")
    ap.add_argument("--confere", action="store_true")
    a = ap.parse_args()
    tools = os.path.join(a.ps3recomp, "tools")
    jobsdir = os.path.join(os.path.dirname(a.saida), "jobs")
    so = set(x for x in a.so.split(",") if x)
    feitos = []
    for fp, tam, nome, img, ce, nota in JOBS:
        dump = os.path.join(a.dumps, "spujob_%016X_%d.bin" % (fp, tam))
        if so and nome not in so:
            # T-080: com --so so os escolhidos sao liftados; os outros so entram no registro se ja tem lift em --saida
            if os.path.exists(os.path.join(a.saida, nome, "spu_recomp.c")):
                feitos.append((fp, tam, nome, img, nota))
            continue
        if not os.path.exists(dump):
            print("FALTA %s: rode o jogo com SPU_DUMP_MISS=%s" % (dump, a.dumps)); return 2
        b = open(dump, "rb").read()
        if len(b) != tam or fnv1a64(b) != fp:
            print("ERRO %s: tamanho %d fp 0x%016X (esperado %d 0x%016X)" % (dump, len(b), fnv1a64(b), tam, fp)); return 2
        print("%s: fp 0x%016X %d B -> imagem %d%s" % (nome, fp, tam, img, " code-end 0x%X" % ce if ce else ""))
        feitos.append((fp, tam, nome, img, nota))
        if a.confere:
            continue
        os.makedirs(jobsdir, exist_ok=True)
        binp = os.path.join(jobsdir, nome + ".bin"); elfp = os.path.join(jobsdir, nome + ".elf")
        open(binp, "wb").write(b)
        subprocess.check_call([sys.executable, os.path.join(tools, "wrap_spu_elf.py"), binp, "--out", elfp,
                               "--entry", "0x0", "--base", "0x0"])
        cmd = [sys.executable, os.path.join(tools, "spu_lifter.py"), "--auto-functions", elfp,
               "--symbol-prefix", nome + "_", "-o", os.path.join(a.saida, nome)]
        if ce:
            cmd += ["--code-end", hex(ce)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        sys.stdout.write("".join(l + "\n" for l in (r.stdout + r.stderr).splitlines()[-4:]))
        if r.returncode:
            print("ERRO no lifter (%d)" % r.returncode); return r.returncode
    if a.confere:
        return 0
    L = ["/* Gerado por scripts/lift_spu_jobs.py (T-075) -- nao edite a mao. Jobs SPURS do LBP Karting (blobs, nao ELFs),",
         " * liftados de work/spujobs/spujob_<fp>_<tamanho>.bin; o fp e spu_workload_fingerprint() sobre os sizeBinary bytes,",
         " * o mesmo do \"[spurs-job] dispatch MISS\". */",
         "#include <stdint.h>", '#include "spu_workload.h"', "", "extern void spu_begin_image(int image_id);", ""]
    for fp, tam, nome, img, nota in feitos:
        L += ["extern void %s_spu_func_00000000(spu_context*);" % nome, "extern void %s_spu_recomp_register(void);" % nome]
    L += ["", "void port_spu_register_jobs(void)", "{"]
    for fp, tam, nome, img, nota in feitos:
        L += ["    /* %s: %s */" % (nome, nota.replace("*/", "* /")),
              "    spu_begin_image(%d); %s_spu_recomp_register();" % (img, nome),
              '    spu_workload_register_img(0x%016XULL, %s_spu_func_00000000, %d, "%s");' % (fp, nome, img, nome)]
    L += ["    spu_begin_image(0);", "}", "",
          "__attribute__((constructor)) static void port_spu_register_jobs_ctor(void)", "{",
          "    port_spu_register_jobs();", "}", ""]
    os.makedirs(a.saida, exist_ok=True)
    open(os.path.join(a.saida, "jobmods_register.c"), "w", newline="\n").write("\n".join(L))
    print("escrito %s (%d job(s))" % (os.path.join(a.saida, "jobmods_register.c"), len(feitos)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
