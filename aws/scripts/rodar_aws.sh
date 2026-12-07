#!/usr/bin/env bash
# Uso: scripts/rodar_aws.sh <run>     (ex.: scripts/rodar_aws.sh 1)
# Roda UMA execucao independente (run) das 3 funcoes na AWS (Parte A5)
# e converte os resultados para dados/aws.csv (Parte A6).
# Rode cada run em um horario diferente (ex.: manha / tarde).
set -euo pipefail
cd "$(dirname "$0")/.."

r="${1:?informe o numero da execucao, 1 a 5}"
# chaves ficam em aws.env (fora do git), se existir
[ -f aws.env ] && source aws.env
: "${AWS_ACCESS_KEY_ID:?exporte AWS_ACCESS_KEY_ID antes}"
: "${AWS_SECRET_ACCESS_KEY:?exporte AWS_SECRET_ACCESS_KEY antes}"

source venv/bin/activate
mkdir -p dados resultados-aws

echo "aws run $r [${BENCHS:-todas}] inicio $(date -u +%FT%TZ) sebs=$(pip show serverless-benchmarks 2>/dev/null | awk '/^Version/{print $2}')" | tee -a dados/caderno.log

# BENCHS permite rodar so parte das funcoes, ex.: BENCHS="210.thumbnailer" scripts/rodar_aws.sh 1
for b in ${BENCHS:-110.dynamic-html 501.graph-pagerank 210.thumbnailer}; do
  jq --arg b "$b" '.experiments["perf-cost"].benchmark=$b' configs/perf_cost_aws.json > configs/cfg.json
  out="resultados-aws/$b/run$r"
  sebs experiment invoke  perf-cost --config configs/cfg.json --deployment aws --output-dir "$out"
  sebs experiment process perf-cost --config configs/cfg.json --deployment aws --output-dir "$out"
  python3 scripts/converter_sebs.py "$out/perf-cost/result.csv" "$r" dados/aws.csv
done

echo "aws run $r fim    $(date -u +%FT%TZ)" | tee -a dados/caderno.log
