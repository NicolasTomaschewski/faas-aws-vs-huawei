#!/usr/bin/env bash
# Teste rapido (A4) de uma lista de benchmarks.
cd ~/projeto-faas
source aws.env
source venv/bin/activate
mkdir -p logs
for b in "$@"; do
  sebs benchmark invoke "$b" small --config configs/perf_cost_aws.json --deployment aws \
       --output-dir teste-a4 --verbose > "logs/a4_$b.log" 2>&1
  echo "$b exit=$?"
  grep -cE "Invoke of function was successful" "logs/a4_$b.log" | sed 's/^/  invocacoes ok: /'
  grep -E "Traceback|ERROR|rror:" "logs/a4_$b.log" | tail -3
done
