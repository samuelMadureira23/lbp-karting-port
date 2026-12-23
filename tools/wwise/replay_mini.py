#!/usr/bin/env python3
"""replay_mini.py (T-273) -- replay AUTONOMO do job Vorbis do Wwise: o `spu_replay_cli` do runtime ligado so com o
lift de sempre do job (imagem 40) e os lifts alternativos de work/spu/lifted_wwise/lifted_rt (relift, IMDCT nativa,
lift tipado). Mesma linha de comando do exe do port (`mini.exe --spu-replay <captura> lift <prefixo>`), mesmas chaves
SPU_WWISE_*, mesmas flags de compilacao do codigo SPU do jogo.

Para que: provar e medir o job fora do jogo sem esperar o build do jogo (15 arquivos, ~40 s, pouca RAM).
O que NAO e: o jogo. Despacho de job, montagem da LS e DMA de verdade nao estao aqui (DMA vem da captura).

Uso: python tools/wwise/replay_mini.py            # compila e imprime o caminho do exe
     python tools/wwise/teste_replay.py --exe work/spu_oraculo/wwise/mini/mini.exe
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oraculo as o

SDK = os.path.join(o.RAIZ, "agents", "lbpk-fable-wwise", "ps3recomp")
if not os.path.isdir(SDK):
    SDK = os.path.join(o.RAIZ, "src", "ps3recomp")
LIFT = os.path.join(o.RAIZ, "work", "spu", "lifted_wwise")
SAIDA = os.path.join(o.RAIZ, "work", "spu_oraculo", "wwise", "mini")
CLANG = r"C:\Program Files\LLVM\bin\clang.exe"
FLAGS = ["-O2", "-msse4.1", "-DSPU_USE_DISPATCH_MT", "-DSPU_SIMD_FORCE", "-DSPU_LS_NODIAG", "-DSPU_FMODE_FIXED",
         "-D_CRT_SECURE_NO_WARNINGS", "-w"]
RUNTIME = ["spu_replay", "spu_workload", "spu_channels", "spu_dispatch_mt", "spu_drain", "spu_lockstep", "spu_coherency",
           "spu_interp", "spu_interp_call", "spu_vm_pagemap", "spu_jobweight", "port_atraso", "spu_tsp_weak"]
ALT = ["wwise_register.c", "akv_native_register.c", "akt_typed_register.c", "akj_typed_register.c",
       os.path.join("job_6affo", "spu_recomp.c")]

MAIN = r"""/* Replay autonomo do job Vorbis do Wwise (gerado por tools/wwise/replay_mini.py, T-273). */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include "spu_workload.h"
extern uint8_t* vm_base;
extern void spu_begin_image(int image_id);
extern void job_6aff_spu_func_00000000(spu_context*);
extern void job_6aff_spu_recomp_register(void);
/*CADEIA_DECL*/
int spu_replay_cli(const char*, const char*, const char*);
int main(int argc, char** argv)
{
    if (argc != 5 || strcmp(argv[1], "--spu-replay")) { fputs("uso: mini --spu-replay <captura> lift <prefixo>", stderr); return 2; }
    vm_base = (uint8_t*)VirtualAlloc(NULL, 0x100000000ULL, MEM_RESERVE, PAGE_READWRITE);
    if (!vm_base) return 2;
    spu_begin_image(40); job_6aff_spu_recomp_register(); spu_begin_image(0);
    spu_workload_register_img(0x6AFF0CB1AB0BB036ULL, job_6aff_spu_func_00000000, 40, "job_6aff");
/*CADEIA_REG*/
    { const char* e = getenv("SPU_REPLAY_REPEAT"); int rep = e ? atoi(e) : 0;
      for (int r = 0; r < rep; r++) if (spu_replay_cli(argv[2], argv[3], argv[4]) != 0) return 1; }
    return spu_replay_cli(argv[2], argv[3], argv[4]);
}
"""

STUBS = r"""/* Stubs de ligacao do replay autonomo (gerado por tools/wwise/replay_mini.py, T-273), alem dos de
 * runtime/spu/tests/test_wwise_jobs_stubs.c. Nada disto e alcancado pelo job Vorbis num replay; os que nao podem
 * ser alcancados saem com codigo 9. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static void nunca(const char* quem) { fprintf(stderr, "[mini] stub alcancado: %s", quem); exit(9); }
volatile unsigned g_spurs_pm_polls, g_spurs_pm_exited, g_wws_batch_gets;
int port_det_on(void) { return 0; }
uint64_t port_det_ns(void) { return 0; }
uint8_t* vm_base;
unsigned int cellGcm_flip_request_count(void) { return 0; }
void lv2_sync_note(char a, uint32_t b, uint64_t c, uint32_t d, uint32_t e, uint32_t f, int64_t g)
{ (void)a; (void)b; (void)c; (void)d; (void)e; (void)f; (void)g; }
void ps3_ft_task_new(uint32_t img, uint32_t taskid) { (void)img; (void)taskid; }
unsigned long ps3port_os_tid(void) { return 0; }
int spu_run_spurs_job(void* entry, int image_id, uint32_t job_ea, uint32_t size)
{ (void)entry; (void)image_id; (void)job_ea; (void)size; nunca("spu_run_spurs_job"); return 0; }
int spurs_run_taskset_policy_probe(void) { nunca("spurs_run_taskset_policy_probe"); return 0; }
"""


def cadeia_jobs():
    """Os outros jobs da cadeia Ak, se o lift_wwise.py ja gerou os alternativos deles."""
    if not os.path.exists(os.path.join(LIFT, "lifted_rt", "cadeia_register.c")):
        return []
    import cadeia
    return cadeia.jobs()


def compila(forca=False):
    os.makedirs(SAIDA, exist_ok=True)
    exe = os.path.join(SAIDA, "mini.exe")
    cj = cadeia_jobs()
    main_c = MAIN.replace("/*CADEIA_DECL*/", "\n".join(
        "extern void %s_spu_func_00000000(spu_context*);\nextern void %s_spu_recomp_register(void);" % (j["nome"], j["nome"])
        for j in cj)).replace("/*CADEIA_REG*/", "\n".join(
            "    spu_begin_image(%d); %s_spu_recomp_register(); spu_begin_image(0);\n"
            "    spu_workload_register_img(0x%016XULL, %s_spu_func_00000000, %d, \"%s\");"
            % (j["img"], j["nome"], j["fp"], j["nome"], j["img"], j["nome"]) for j in cj))
    inc = ["-I", os.path.join(SDK, "runtime", "spu"), "-I", os.path.join(SDK, "runtime"),
           "-I", os.path.join(SDK, "runtime", "memory"), "-I", os.path.join(SDK, "include"),
           "-I", os.path.join(LIFT, "lifted_rt")]
    for nome, txt in (("mini_main.c", main_c), ("mini_stubs.c", STUBS)):
        p = os.path.join(SAIDA, nome)
        if not os.path.exists(p) or open(p, encoding="utf-8").read() != txt:
            open(p, "w", encoding="utf-8", newline="\n").write(txt)
    fontes = [os.path.join(SAIDA, "mini_main.c"), os.path.join(SAIDA, "mini_stubs.c"),
              os.path.join(SDK, "runtime", "spu", "tests", "test_wwise_jobs_stubs.c"),
              os.path.join(LIFT, "lifted", "job_6aff", "spu_recomp.c")]
    fontes += [os.path.join(SDK, "runtime", "spu", f + ".c") for f in RUNTIME]
    fontes += [os.path.join(LIFT, "lifted_rt", f) for f in ALT]
    if cj:
        fontes.append(os.path.join(LIFT, "lifted_rt", "cadeia_register.c"))
    for j in cj:
        fontes += [os.path.join(LIFT, "lifted", j["nome"], "spu_recomp.c"),
                   os.path.join(LIFT, "lifted_rt", j["nome"] + "o", "spu_recomp.c"),
                   os.path.join(LIFT, "lifted_rt", j["pref_tip"] + "typed_register.c")]
    objs, mudou = [], forca
    for i, f in enumerate(fontes):
        ob = os.path.join(SAIDA, "%02d_%s_%s.o" % (i, os.path.basename(os.path.dirname(f)),
                                                    os.path.splitext(os.path.basename(f))[0]))
        objs.append(ob)
        # sem rastrear cabecalhos: qualquer .h/.inc mais novo no runtime ou no lifted_rt recompila tudo (--forca)
        if forca or not os.path.exists(ob) or os.path.getmtime(ob) < os.path.getmtime(f):
            subprocess.check_call([CLANG, "-c"] + FLAGS + inc + [f, "-o", ob])
            mudou = True
    if mudou or not os.path.exists(exe):
        subprocess.check_call([CLANG] + objs + ["-o", exe, "-lsynchronization"])
    return exe


if __name__ == "__main__":
    print(compila("--forca" in sys.argv))
