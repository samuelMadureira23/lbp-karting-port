#!/usr/bin/env python3
"""cadeia.py (T-273) -- os outros jobs SPU da cadeia Ak/Wwise que ja rodam liftados, alem do Vorbis (6AFF).

Para cada um: um lift alternativo (imagem propria, mesma traducao do lift de sempre, sem passes novos) que so serve
de porta para o LIFT TIPADO do job inteiro, posto na cabeca da funcao de entrada. Chaves:
  SPU_WWISE_FAST=1        o despacho usa a imagem alternativa (sem a chave seguinte roda igual ao lift de sempre)
  SPU_WWISE_TYPED_JOB=1   o job inteiro pelo lift tipado
  SPU_WWISE_TYPED_SKIP=62b1,68f5   deixa estes jobs no lift comum (para isolar um que divirja)

fp, tamanho e code_end vem de scripts/lift_spu_jobs.py (a tabela do lift de sempre).
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))
import lift_spu_jobs      # noqa: E402

# nome, imagem alternativa. Ids 70..77: livres (40..53 jobs de sempre, 56 o Vorbis alternativo, 100 a politica) e
# fora dos que tem tratamento especial no runtime: 1, 3, 6, 10, 11, 22, 23, 900, 901 e a faixa 60..63, que o
# spu_workload.c reserva ao lift opt-in de TAREFAS da T-126/T-198 (uma imagem alternativa de job ali mudaria de ramo).
# Fora: job_ba1a e job_64d9 estao na tabela mas o jogo nao usa o lift deles (rodam no interpretador, imagem 901).
ALT = [("job_9f1c", 70), ("job_7b1d", 71), ("job_62b1", 72), ("job_0544", 73), ("job_68f5", 74),
       ("job_3858", 75), ("job_e557", 76), ("job_dc7c", 77)]


def jobs():
    """[{nome, fp, tam, img, alt, code_end, curto, pref_lift, pref_tip}] dos jobs da cadeia (sem o 6AFF)."""
    tab = {j[2]: j for j in lift_spu_jobs.JOBS}
    out = []
    for nome, alt in ALT:
        fp, tam, _, img, ce, _ = tab[nome]
        curto = nome.split("_")[1]
        out.append({"nome": nome, "fp": fp, "tam": tam, "img": img, "alt": alt, "code_end": ce or (tam & ~3),
                    "ce_lift": ce, "curto": curto, "pref_lift": nome + "o_", "pref_tip": "t" + curto + "_",
                    "bin": os.path.join(RAIZ, "work", "spu", "jobs", nome + ".bin"),
                    "elf": os.path.join(RAIZ, "work", "spu", "jobs", nome + ".elf")})
    return out


def por_fp():
    d = {j["fp"]: j for j in jobs()}
    return d


if __name__ == "__main__":
    for j in jobs():
        print("%s fp %016X %6d B  imagem %d -> %d" % (j["nome"], j["fp"], j["tam"], j["img"], j["alt"]))
