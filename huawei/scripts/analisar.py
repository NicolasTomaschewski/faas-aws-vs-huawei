#!/usr/bin/env python3
"""analisar.py - estatisticas, testes e graficos a partir de dados/consolidado.csv.

Esperado: uma linha por invocacao, com as colunas
provider, benchmark, memory_mb, mode, run, client_time_us, exec_time_us, is_cold, error
(provider: "aws" e "huawei")

Alteracao em relacao ao guia: o Mann-Whitney e calculado para exec_time (metrica principal
entre provedores, nao depende do cliente) e para client_time (secundaria).
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ENTRADA = sys.argv[1] if len(sys.argv) > 1 else "dados/consolidado.csv"
SAIDA = "resultados"
os.makedirs(SAIDA, exist_ok=True)

df = pd.read_csv(ENTRADA)
total = len(df)
df["falhou"] = df["error"].notna() & (df["error"].astype(str) != "")

# 1) taxa de erros por cenario (antes de filtrar)
erros = (df.groupby(["provider", "benchmark", "memory_mb", "mode"])["falhou"]
         .mean().mul(100).rename("taxa_erro_%").reset_index())

# 2) remove falhas e invocacoes do tipo errado (ex.: warm que veio fria)
ok = df[~df["falhou"]].copy()
ok["is_cold"] = ok["is_cold"].astype(str).str.lower().isin(["true", "1"])
ok = ok[(ok["mode"] == "cold") == ok["is_cold"]]
ok["client_ms"] = ok["client_time_us"] / 1000
ok["exec_ms"] = ok["exec_time_us"] / 1000
print(f"{total} invocacoes lidas, {len(ok)} validas")


def ic95(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return np.nan
    return stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))


# 3) estatisticas por cenario: media das medianas das execucoes independentes
por_run = (ok.groupby(["provider", "benchmark", "memory_mb", "mode", "run"])
           [["client_ms", "exec_ms"]].median().reset_index())
resumo = (por_run.groupby(["provider", "benchmark", "memory_mb", "mode"])
          .agg(n_runs=("run", "nunique"),
               client_media_ms=("client_ms", "mean"),
               client_dp_ms=("client_ms", "std"),
               client_ic95_ms=("client_ms", ic95),
               exec_media_ms=("exec_ms", "mean"),
               exec_dp_ms=("exec_ms", "std"),
               exec_ic95_ms=("exec_ms", ic95))
          .reset_index()
          .merge(erros, on=["provider", "benchmark", "memory_mb", "mode"], how="left"))
resumo.to_csv(f"{SAIDA}/resumo.csv", index=False)
print(resumo.round(2).to_string(index=False))

# 4) AWS x Huawei em cada cenario: Mann-Whitney (nao assume normalidade)
linhas = []
for (b, m, mode), g in ok.groupby(["benchmark", "memory_mb", "mode"]):
    for metrica, col in (("exec_time", "exec_ms"), ("client_time", "client_ms")):
        a = g[g.provider == "aws"][col].dropna()
        h = g[g.provider == "huawei"][col].dropna()
        if len(a) > 1 and len(h) > 1:
            u, pval = stats.mannwhitneyu(a, h, alternative="two-sided")
            linhas.append({"benchmark": b, "memory_mb": m, "mode": mode, "metrica": metrica,
                           "mediana_aws_ms": a.median(), "mediana_huawei_ms": h.median(),
                           "U": u, "p_valor": pval, "diferenca_significativa": pval < 0.05})
testes = pd.DataFrame(linhas)
testes.to_csv(f"{SAIDA}/testes.csv", index=False)
if len(testes):
    print(testes.round(4).to_string(index=False))
else:
    print("Nenhum teste calculado (faltam dados de um dos provedores).")

# 5) boxplots: um arquivo por benchmark e modo (latencia ponta a ponta e tempo de execucao)
for (b, mode), g in ok.groupby(["benchmark", "mode"]):
    for col, rotulo, sufixo in (("client_ms", "Latencia ponta a ponta (ms)", "client"),
                                ("exec_ms", "Tempo de execucao (ms)", "exec")):
        grupos, rotulos = [], []
        for (prov, mem), gg in g.groupby(["provider", "memory_mb"]):
            grupos.append(gg[col].dropna())
            rotulos.append(f"{prov}\n{mem} MB")
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.boxplot(grupos, showfliers=False)
        ax.set_xticks(range(1, len(rotulos) + 1))
        ax.set_xticklabels(rotulos)
        ax.set_ylabel(rotulo)
        ax.set_title(f"{b} - {mode}")
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        fig.savefig(f"{SAIDA}/box_{b}_{mode}_{sufixo}.png", dpi=150)
        plt.close(fig)
print(f"Arquivos gravados em {SAIDA}/")
