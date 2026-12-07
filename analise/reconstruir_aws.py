#!/usr/bin/env python3
"""reconstruir_aws.py - refaz o CSV da AWS a partir dos result.csv do SeBS ja coletados,
incluindo o tempo faturado (billing_duration_ms). Nao faz nenhuma nova coleta.

Uso: python3 reconstruir_aws.py <pasta resultados-aws> <saida.csv>

provider_time do SeBS = duracao informada pela AWS (us). A AWS cobra em incrementos de 1 ms,
entao billing_duration_ms = ceil(provider_time / 1000).
"""
import glob
import math
import os
import re
import sys

import pandas as pd

raiz, saida = sys.argv[1], sys.argv[2]
partes = []
for f in sorted(glob.glob(os.path.join(raiz, "*", "run*", "perf-cost", "result.csv"))):
    m = re.search(r"([0-9]{3}\.[^/\\]+)[/\\]run([0-9]+)[/\\]", f)
    bench, run = m.group(1), int(m.group(2))
    d = pd.read_csv(f)
    partes.append(pd.DataFrame({
        "provider": "aws",
        "benchmark": bench,
        "memory_mb": d["memory"],
        "mode": d["type"],
        "run": run,
        "is_cold": d["is_cold"],
        "client_time_us": d["client_time"],
        "exec_time_us": d["exec_time"],
        "billing_duration_ms": d["provider_time"].map(lambda us: math.ceil(us / 1000)),
        "memory_used_mb": d["mem_used"],
        "error": "",
    }))
out = pd.concat(partes, ignore_index=True)
out.to_csv(saida, index=False)
print(f"{len(out)} linhas de {len(partes)} arquivos -> {saida}")
