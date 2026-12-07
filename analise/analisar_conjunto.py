#!/usr/bin/env python3
"""analisar_conjunto.py - limpeza e comparacao AWS Lambda x Huawei FunctionGraph.

Usa apenas os dados ja coletados (nenhuma coleta nova):
  dados/aws.csv     (reconstruir_aws.py, a partir dos result.csv do SeBS)
  dados/huawei.csv  (huawei_dataset_1.csv do colega)

Saidas em resultados/:
  qualidade.csv     contagens, erros e descartes por cenario (limpeza)
  resumo.csv        estatisticas por cenario (mediana, p95, CV, IC95 entre execucoes)
  cold_start.csv    cold start estimado = mediana(client cold) - mediana(client warm), por provedor
  testes.csv        Wilcoxon rank-sum (= Mann-Whitney) AWS x Huawei com correcao de Holm
  fatores.csv       efeito da memoria x efeito do provedor no exec_time
  custos.csv        custo por 1 milhao de requisicoes
  hipoteses.csv     veredito de H1, H2 e H3
  fig_*.png         graficos
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

# --------------------------------------------------------------------------------------
# Parametros
# --------------------------------------------------------------------------------------
SAIDA = "resultados"
CENARIO = ["provider", "benchmark", "memory_mb", "mode"]

# O thumbnailer usou imagens de entrada diferentes em cada provedor:
# vale dentro de cada provedor, mas nao entra na comparacao AWS x Huawei.
NAO_COMPARAVEIS = {"210.thumbnailer"}

# O wrapper do SeBS na AWS importa o codigo da funcao DENTRO do trecho cronometrado
# (benchmarks/wrappers/aws/python/handler.py), o da Huawei importa antes. No cold, o exec_time
# da AWS inclui a importacao e o da Huawei nao; no warm a importacao ja esta em cache.
# Por isso o exec_time so e comparado entre provedores no modo warm; o cold e comparado
# pelo cold start estimado no cliente (cold - warm), medido igual nos dois.
MODOS_EXEC_COMPARAVEIS = {"warm"}

# Precos (US$). AWS Lambda us-east-1, x86 (aws.amazon.com/lambda/pricing).
PRECO = {
    "aws": {"req_por_milhao": 0.20, "gb_s": 0.0000166667},
    # Huawei FunctionGraph LA-Sao Paulo1 (sa-brazil-1), calculadora oficial
    # huaweicloud.com/intl/en-us/pricing/calculator.html?tab=detail#/function, consultada em 06/12/2026.
    # (Disco: US$ 0,0000000586/GB-s, desprezivel aqui e nao incluido.)
    "huawei": {"req_por_milhao": 0.20, "gb_s": 0.00001667},
}

# A pagina de precos da Huawei diz que a duracao e arredondada para cima em multiplos de 100 ms,
# mas o billing_duration_ms devolvido pela plataforma vem em ms. Calculamos os dois cenarios.
ARREDONDAMENTO_MS = {"aws": 1, "huawei": 100}

os.makedirs(SAIDA, exist_ok=True)


# --------------------------------------------------------------------------------------
# 1) Leitura e limpeza
# --------------------------------------------------------------------------------------
def ler(caminho):
    d = pd.read_csv(caminho)
    d["error"] = d["error"].astype(object).fillna("").astype(str)
    d["is_cold"] = d["is_cold"].astype(str).str.lower().isin(["true", "1"])
    return d


df = pd.concat([ler("dados/aws.csv"), ler("dados/huawei.csv")], ignore_index=True)
df["falhou"] = df["error"] != ""
df["tipo_certo"] = (df["mode"] == "cold") == df["is_cold"]
df["valida"] = ~df["falhou"] & df["tipo_certo"]

qualidade = (df.groupby(CENARIO)
             .agg(invocacoes=("valida", "size"),
                  com_erro=("falhou", "sum"),
                  tipo_errado=("tipo_certo", lambda s: int((~s).sum())),
                  validas=("valida", "sum"),
                  execucoes=("run", "nunique"))
             .reset_index())
qualidade["taxa_erro_%"] = 100 * qualidade["com_erro"] / qualidade["invocacoes"]
qualidade["descartadas_%"] = 100 * (1 - qualidade["validas"] / qualidade["invocacoes"])
qualidade["comparavel_entre_provedores"] = (~qualidade["benchmark"].isin(NAO_COMPARAVEIS)
                                            & qualidade["mode"].isin(MODOS_EXEC_COMPARAVEIS))
qualidade.to_csv(f"{SAIDA}/qualidade.csv", index=False)

ok = df[df["valida"]].copy()
ok["exec_ms"] = ok["exec_time_us"] / 1000
ok["client_ms"] = ok["client_time_us"] / 1000
ok["gb_s"] = ok["billing_duration_ms"] / 1000 * ok["memory_mb"] / 1024
ok.to_csv("dados/consolidado_limpo.csv", index=False)


# --------------------------------------------------------------------------------------
# 2) Estatisticas: primeiro por execucao, depois entre as 5 execucoes (P1, P5)
# --------------------------------------------------------------------------------------
def ic95(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return np.nan
    return stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))


def p95(x):
    return np.percentile(x, 95)


def cv(x):
    return np.std(x, ddof=1) / np.mean(x) if len(x) > 1 else np.nan


por_run = (ok.groupby(CENARIO + ["run"])
           .agg(n=("exec_ms", "size"),
                exec_med=("exec_ms", "median"), exec_p95=("exec_ms", p95), exec_cv=("exec_ms", cv),
                client_med=("client_ms", "median"), client_p95=("client_ms", p95))
           .reset_index())

resumo = (por_run.groupby(CENARIO)
          .agg(execucoes=("run", "nunique"), n_total=("n", "sum"),
               exec_mediana_ms=("exec_med", "mean"), exec_dp_ms=("exec_med", "std"),
               exec_ic95_ms=("exec_med", ic95), exec_p95_ms=("exec_p95", "mean"),
               exec_cv_medio=("exec_cv", "mean"),
               client_mediana_ms=("client_med", "mean"), client_ic95_ms=("client_med", ic95),
               client_p95_ms=("client_p95", "mean"))
          .reset_index()
          .merge(qualidade[CENARIO + ["taxa_erro_%", "comparavel_entre_provedores"]], on=CENARIO))
resumo.to_csv(f"{SAIDA}/resumo.csv", index=False)


# --------------------------------------------------------------------------------------
# 3) Cold start = mediana(client cold) - mediana(client warm), dentro do provedor e da execucao.
#    A rede ate o provedor aparece nos dois termos e se cancela.
# --------------------------------------------------------------------------------------
cs_run = (por_run.pivot_table(index=["provider", "benchmark", "memory_mb", "run"],
                              columns="mode", values="client_med")
          .dropna().reset_index())
cs_run["cold_start_ms"] = cs_run["cold"] - cs_run["warm"]
cold_start = (cs_run.groupby(["provider", "benchmark", "memory_mb"])
              .agg(execucoes=("run", "nunique"),
                   cold_start_ms=("cold_start_ms", "mean"),
                   cold_start_ic95_ms=("cold_start_ms", ic95))
              .reset_index())
cold_start.to_csv(f"{SAIDA}/cold_start.csv", index=False)


# --------------------------------------------------------------------------------------
# 4) Testes AWS x Huawei no exec_time (P6) + correcao de Holm
# --------------------------------------------------------------------------------------
def holm(p):
    p = np.asarray(p, dtype=float)
    ordem = np.argsort(p)
    m = len(p)
    ajust = np.empty(m)
    acum = 0.0
    for i, k in enumerate(ordem):
        acum = max(acum, (m - i) * p[k])
        ajust[k] = min(1.0, acum)
    return ajust


linhas = []
for (b, mem, mode), g in ok.groupby(["benchmark", "memory_mb", "mode"]):
    if b in NAO_COMPARAVEIS or mode not in MODOS_EXEC_COMPARAVEIS:
        continue
    a = g.loc[g.provider == "aws", "exec_ms"]
    h = g.loc[g.provider == "huawei", "exec_ms"]
    if len(a) < 2 or len(h) < 2:
        continue
    u, p = stats.mannwhitneyu(a, h, alternative="two-sided")
    linhas.append({"benchmark": b, "memory_mb": mem, "mode": mode,
                   "n_aws": len(a), "n_huawei": len(h),
                   "mediana_aws_ms": a.median(), "mediana_huawei_ms": h.median(),
                   "razao_huawei_sobre_aws": h.median() / a.median(),
                   "mais_rapido": "aws" if a.median() < h.median() else "huawei",
                   "U": u, "p_valor": p})
testes = pd.DataFrame(linhas)
testes["p_holm"] = holm(testes["p_valor"])
testes["significativo_5%"] = testes["p_holm"] < 0.05
testes.to_csv(f"{SAIDA}/testes.csv", index=False)


# --------------------------------------------------------------------------------------
# 5) Fatores: a metrica muda mais com a memoria ou com o provedor?
#    Efeito = razao maior/menor (>= 1), media entre os niveis do outro fator.
#    warm -> exec_time; cold -> cold start estimado (cold - warm no cliente).
# --------------------------------------------------------------------------------------
def efeitos(valor, b):
    def r(x, y):
        return max(x, y) / min(x, y)
    e_mem = np.mean([r(valor(p, b, 512), valor(p, b, 1024)) for p in ["aws", "huawei"]])
    e_prov = np.mean([r(valor("aws", b, m), valor("huawei", b, m)) for m in [512, 1024]])
    return e_mem, e_prov


med = ok.groupby(CENARIO)["exec_ms"].median()
csv_ = cold_start.set_index(["provider", "benchmark", "memory_mb"])["cold_start_ms"]
metricas = {
    "exec_time warm": lambda p, b, m: med[(p, b, m, "warm")],
    "cold start": lambda p, b, m: csv_[(p, b, m)],
}
fat = []
for b in sorted(ok["benchmark"].unique()):
    if b in NAO_COMPARAVEIS:
        continue
    for nome, valor in metricas.items():
        e_mem, e_prov = efeitos(valor, b)
        fat.append({"benchmark": b, "metrica": nome,
                    "efeito_memoria_x": e_mem, "efeito_provedor_x": e_prov,
                    "fator_dominante": "memoria" if e_mem > e_prov else "provedor"})
fatores = pd.DataFrame(fat)
fatores.to_csv(f"{SAIDA}/fatores.csv", index=False)


# --------------------------------------------------------------------------------------
# 6) Custo por 1 milhao de requisicoes (P8) - modelo pay-per-use sem cota gratuita
# --------------------------------------------------------------------------------------
passo = ok["provider"].map(ARREDONDAMENTO_MS)
ok["gb_s_arred"] = np.ceil(ok["billing_duration_ms"] / passo) * passo / 1000 * ok["memory_mb"] / 1024
custo = (ok.groupby(CENARIO)
         .agg(billing_ms_medio=("billing_duration_ms", "mean"), gb_s_medio=("gb_s", "mean"),
              gb_s_arred_medio=("gb_s_arred", "mean"))
         .reset_index())
custo["gb_s_por_milhao"] = custo["gb_s_medio"] * 1e6


def usd(linha, col="gb_s_medio"):
    pr = PRECO[linha["provider"]]
    if pr["gb_s"] is None:
        return np.nan
    return pr["req_por_milhao"] + linha[col] * 1e6 * pr["gb_s"]


custo["usd_por_milhao"] = custo.apply(usd, axis=1)
custo["usd_por_milhao_arred_100ms"] = custo.apply(lambda l: usd(l, "gb_s_arred_medio"), axis=1)
# o custo usa o tempo faturado pelo provedor (nao o exec_time do wrapper), entao o cold
# tambem e comparavel; so o thumbnailer fica de fora.
custo["comparavel_entre_provedores"] = ~custo["benchmark"].isin(NAO_COMPARAVEIS)
custo.to_csv(f"{SAIDA}/custos.csv", index=False)


# --------------------------------------------------------------------------------------
# 7) Hipoteses
# --------------------------------------------------------------------------------------
hip = []
# H1 (Copik et al., 2021): a Lambda tem o melhor desempenho warm.
for _, t in testes[testes["mode"] == "warm"].iterrows():
    if not t["significativo_5%"]:
        v = "inconclusiva (sem diferenca significativa)"
    else:
        v = "confirmada" if t["mais_rapido"] == "aws" else "refutada"
    hip.append({"hipotese": "H1", "benchmark": t["benchmark"], "memory_mb": t["memory_mb"],
                "evidencia": f"mediana AWS {t['mediana_aws_ms']:.1f} ms x Huawei "
                             f"{t['mediana_huawei_ms']:.1f} ms; p_holm={t['p_holm']:.2g}",
                "veredito": v})
# H2 (Copik et al., 2021): mais memoria reduz o cold start, mas o efeito nao e igual entre provedores.
for (p, b), g in cold_start.groupby(["provider", "benchmark"]):
    g = g.set_index("memory_mb")
    if 512 not in g.index or 1024 not in g.index:
        continue
    c512, c1024 = g.loc[512, "cold_start_ms"], g.loc[1024, "cold_start_ms"]
    red = 100 * (c512 - c1024) / c512
    hip.append({"hipotese": "H2", "benchmark": b, "memory_mb": "512->1024",
                "evidencia": f"{p}: cold start {c512:.0f} -> {c1024:.0f} ms ({red:+.0f}% de reducao)",
                "veredito": "memoria reduz o cold start" if red > 0 else "memoria nao reduz o cold start"})
# H3: o custo por requisicao varia mais com a memoria do que com o provedor.
cc = custo[custo["comparavel_entre_provedores"] & custo["usd_por_milhao"].notna()]
if cc["provider"].nunique() < 2:
    hip.append({"hipotese": "H3", "benchmark": "todos", "memory_mb": "-",
                "evidencia": "preco da Huawei nao preenchido em PRECO",
                "veredito": "pendente"})
else:
    for (b, mode), g in cc.groupby(["benchmark", "mode"]):
        c = g.set_index(["provider", "memory_mb"])["usd_por_milhao"]
        e_mem = np.mean([max(c[(p, 512)], c[(p, 1024)]) / min(c[(p, 512)], c[(p, 1024)])
                         for p in ["aws", "huawei"]])
        e_prov = np.mean([max(c[("aws", m)], c[("huawei", m)]) / min(c[("aws", m)], c[("huawei", m)])
                          for m in [512, 1024]])
        hip.append({"hipotese": "H3", "benchmark": b, "memory_mb": mode,
                    "evidencia": f"variacao por memoria {e_mem:.2f}x; por provedor {e_prov:.2f}x",
                    "veredito": "confirmada" if e_mem > e_prov else "refutada"})
hipoteses = pd.DataFrame(hip)
hipoteses.to_csv(f"{SAIDA}/hipoteses.csv", index=False)


# --------------------------------------------------------------------------------------
# 8) Graficos
# --------------------------------------------------------------------------------------
CORES = {"aws": "#E07B00", "huawei": "#C7000B"}

for mode in ["warm"]:  # cold: exec_time nao comparavel (ver MODOS_EXEC_COMPARAVEIS)
    bench = sorted(ok["benchmark"].unique())
    fig, axes = plt.subplots(1, len(bench), figsize=(4.2 * len(bench), 4))
    for ax, b in zip(axes, bench):
        grupos, rot, cores = [], [], []
        for p in ["aws", "huawei"]:
            for m in [512, 1024]:
                x = ok[(ok.provider == p) & (ok.benchmark == b) & (ok.memory_mb == m) & (ok["mode"] == mode)]
                grupos.append(x["exec_ms"])
                rot.append(f"{p}\n{m} MB")
                cores.append(CORES[p])
        bp = ax.boxplot(grupos, showfliers=False, patch_artist=True)
        for patch, c in zip(bp["boxes"], cores):
            patch.set_facecolor(c)
            patch.set_alpha(0.55)
        ax.set_xticks(range(1, len(rot) + 1), rot, fontsize=8)
        ax.set_yscale("log")
        ax.set_title(b + (" *" if b in NAO_COMPARAVEIS else ""), fontsize=10)
        ax.grid(axis="y", alpha=0.3, which="both")
    axes[0].set_ylabel("Tempo de execucao (ms, escala log)")
    fig.suptitle(f"Tempo de execucao - {mode}"
                 + ("   (* entradas diferentes: nao comparar provedores)" if NAO_COMPARAVEIS else ""),
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(f"{SAIDA}/fig_exec_{mode}.png", dpi=150)
    plt.close(fig)

fig, ax = plt.subplots(figsize=(9, 4))
pos, labels = [], []
x = 0.0
for b in sorted(cold_start["benchmark"].unique()):
    inicio = x
    for p in ["aws", "huawei"]:
        for m in [512, 1024]:
            r = cold_start[(cold_start.provider == p) & (cold_start.benchmark == b) & (cold_start.memory_mb == m)]
            if r.empty:
                continue
            ax.bar(x, r["cold_start_ms"].iloc[0], yerr=r["cold_start_ic95_ms"].iloc[0],
                   color=CORES[p], alpha=0.5 if m == 512 else 0.95, capsize=3)
            pos.append(x)
            labels.append(f"{p}\n{m}")
            x += 1
    ax.text((inicio + x - 1) / 2, 1.01, b + (" *" if b in NAO_COMPARAVEIS else ""),
            transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=8)
    x += 0.6
ax.set_xticks(pos, labels, fontsize=7)
ax.set_ylabel("Cold start estimado (ms)")
ax.set_title("Cold start = mediana cold - mediana warm (client), IC 95% entre execucoes\n"
             "(* entradas diferentes entre provedores)", fontsize=9, pad=18)
ax.grid(axis="y", alpha=0.3)
fig.tight_layout()
fig.savefig(f"{SAIDA}/fig_cold_start.png", dpi=150)
plt.close(fig)

# --------------------------------------------------------------------------------------
pd.set_option("display.width", 200)
print(f"{len(df)} invocacoes lidas, {len(ok)} validas ({len(df) - len(ok)} descartadas)\n")
print("QUALIDADE (resumo por provedor)")
print(qualidade.groupby("provider")[["invocacoes", "com_erro", "tipo_errado", "validas"]].sum().to_string(), "\n")
print("TESTES AWS x HUAWEI (exec_time)")
print(testes[["benchmark", "memory_mb", "mode", "mediana_aws_ms", "mediana_huawei_ms",
              "razao_huawei_sobre_aws", "p_holm", "significativo_5%"]].round(4).to_string(index=False), "\n")
print("COLD START (ms)")
print(cold_start.round(1).to_string(index=False), "\n")
print("FATORES")
print(fatores.round(2).to_string(index=False), "\n")
print("CUSTO POR 1 MILHAO DE REQUISICOES (US$)")
print(custo[["provider", "benchmark", "memory_mb", "mode", "billing_ms_medio",
             "usd_por_milhao", "usd_por_milhao_arred_100ms"]].round(2).to_string(index=False), "\n")
print("HIPOTESES")
print(hipoteses.to_string(index=False))
