#!/usr/bin/env bash
# coletar_huawei.sh - roda UMA rodada (execucao independente) completa no Huawei FunctionGraph:
# 3 benchmarks x 2 memorias x 2 modos (warm e cold) = 12 cenarios, gravando em dados/huawei.csv.
#
# Uso (na raiz do projeto, com venv ativo e HW_* exportadas):
#   bash scripts/coletar_huawei.sh 1          # rodada 1
#   bash scripts/coletar_huawei.sh 2          # outra rodada, em outro horario
# Varias rodadas seguidas (NAO recomendado, pois nao sao independentes no tempo):
#   bash scripts/coletar_huawei.sh 1 2 3 4 5
#
# Retomavel: cenarios ja presentes no CSV para aquela rodada sao pulados.
set -uo pipefail

OUT=dados/huawei.csv
LOG=dados/log_coleta_huawei.txt
WARM_N=55
WARM_C=10
COLD_N=11

if [ $# -eq 0 ]; then echo "Uso: bash scripts/coletar_huawei.sh <rodada> [<rodada> ...]"; exit 1; fi
for v in HW_DOMAIN HW_IAM_USER HW_IAM_PASSWORD HW_PROJECT_ID; do
  if [ -z "${!v:-}" ]; then echo "Variavel $v nao definida"; exit 1; fi
done
mkdir -p dados

# benchmark | prefixo do nome da funcao
BENCHES="
110.dynamic-html|sebs-110-dynamic-html
501.graph-pagerank|sebs-501-graph-pagerank
210.thumbnailer|sebs-210-thumbnailer
"

cenario() {  # $1=benchmark $2=funcao $3=memoria $4=modo $5=rodada
  local B="$1" F="$2" M="$3" MODE="$4" R="$5"
  if [ -f "$OUT" ] && grep -q "^huawei,$B,$M,$MODE,$R," "$OUT"; then
    echo "[pulado] $B ${M}MB $MODE rodada $R (ja existe em $OUT)"; return 0
  fi
  local N C
  if [ "$MODE" = "warm" ]; then N=$WARM_N; C=$WARM_C; else N=$COLD_N; C=1; fi
  echo "[$(date '+%H:%M:%S')] $B ${M}MB $MODE rodada $R ($N invocacoes)"
  python3 scripts/bench_huawei.py --function "$F" --payload "payloads/$B.json" \
    --benchmark "$B" --memory "$M" --mode "$MODE" --run "$R" \
    --invocations "$N" --concurrency "$C" --out "$OUT" >/dev/null
}

FALHAS=0
for R in "$@"; do
  echo "================ RODADA $R - inicio $(date '+%Y-%m-%d %H:%M:%S %Z') ================"
  echo "rodada $R inicio $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$LOG"
  for ITEM in $BENCHES; do
    B="${ITEM%%|*}"; BASE="${ITEM##*|}"
    if [ ! -f "payloads/$B.json" ]; then echo "payload ausente: payloads/$B.json"; FALHAS=$((FALHAS+1)); continue; fi
    for M in 512 1024; do
      for MODE in warm cold; do
        if ! cenario "$B" "$BASE-$M" "$M" "$MODE" "$R"; then
          echo "FALHA: $B ${M}MB $MODE rodada $R"; FALHAS=$((FALHAS+1))
        fi
      done
    done
  done
  echo "rodada $R fim $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$LOG"
done

echo "Concluido. Falhas de execucao do script: $FALHAS"
echo "Linhas por cenario ate agora:"
python3 - <<'PY'
import csv, collections
c = collections.Counter()
try:
    for r in csv.DictReader(open("dados/huawei.csv")):
        c[(r["benchmark"], r["memory_mb"], r["mode"], r["run"])] += 1
    for k in sorted(c): print("  ", *k, "->", c[k])
except FileNotFoundError:
    print("   (sem dados)")
PY
