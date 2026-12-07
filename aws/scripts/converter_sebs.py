#!/usr/bin/env python3
"""converter_sebs.py - leva o result.csv do SeBS para o formato comum.
Uso: python3 converter_sebs.py <result.csv> <run> <saida.csv>
Confira os nomes das colunas e ajuste MAPA se necessario.
"""
import os
import sys

import pandas as pd

entrada, run, saida = sys.argv[1], int(sys.argv[2]), sys.argv[3]
df = pd.read_csv(entrada)
print("Colunas encontradas:", list(df.columns))

# O SeBS 1.2.1 nao grava o nome do benchmark no result.csv:
# tira do caminho resultados-aws/<benchmark>/run<r>/perf-cost/result.csv
if "benchmark" not in df.columns:
    partes = os.path.normpath(entrada).split(os.sep)
    df["benchmark"] = next(p for p in partes if p[:3].isdigit() and "." in p)

# coluna do SeBS -> coluna do formato comum (todas em microssegundos)
MAPA = {
    "benchmark": "benchmark",
    "memory": "memory_mb",
    "type": "mode",
    "is_cold": "is_cold",
    "client_time": "client_time_us",
    "exec_time": "exec_time_us",
}
faltando = [c for c in MAPA if c not in df.columns]
if faltando:
    raise SystemExit(f"Colunas nao encontradas: {faltando}. Ajuste MAPA.")

out = df[list(MAPA)].rename(columns=MAPA)
out.insert(0, "provider", "aws")
out["run"] = run
out["error"] = ""
out.to_csv(saida, mode="a", index=False, header=not os.path.exists(saida))
print(f"{len(out)} linhas adicionadas a {saida}")
