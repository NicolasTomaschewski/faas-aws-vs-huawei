#!/usr/bin/env bash
# Resumo por execucao: n, tipo certo e medianas de exec_time por cenario.
cd ~/projeto-faas
source venv/bin/activate
python - <<'EOF'
import pandas as pd
d = pd.read_csv("dados/aws.csv")
print(len(d), "linhas em dados/aws.csv; execucoes:", sorted(d["run"].unique()))
d["ok"] = (d["mode"] == "cold") == d["is_cold"].astype(str).str.lower().eq("true")
print("invocacoes do tipo errado:", int((~d["ok"]).sum()))
t = d.pivot_table(index=["benchmark", "memory_mb", "mode"], columns="run",
                  values="exec_time_us", aggfunc="median") / 1000
print("\nmediana exec_time (ms) por execucao")
print(t.round(1).to_string())
n = d.pivot_table(index=["benchmark", "memory_mb", "mode"], columns="run",
                  values="exec_time_us", aggfunc="size")
print("\ninvocacoes por cenario e execucao:", sorted(set(n.values.ravel())))
EOF
