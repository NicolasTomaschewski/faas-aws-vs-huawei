#!/usr/bin/env bash
# Faz o SeBS repassar AWS_SESSION_TOKEN ao boto3 (necessario no AWS Academy Learner Lab,
# que usa credenciais temporarias). Idempotente.
set -euo pipefail
cd ~/projeto-faas/serverless-benchmarks
for f in sebs/aws/config.py sebs/aws/aws.py sebs/aws/dynamodb.py sebs/aws/s3.py; do
  if grep -q "aws_session_token" "$f"; then
    echo "ja aplicado: $f"; continue
  fi
  # depois de cada linha 'aws_secret_access_key=...,' insere a linha do token com a mesma indentacao
  sed -i -E 's/^([[:space:]]*)(aws_secret_access_key=[^\n]*,)$/\1\2\n\1aws_session_token=os.environ.get("AWS_SESSION_TOKEN"),/' "$f"
  grep -q "^import os" "$f" || sed -i '0,/^import /s//import os\nimport /' "$f"
  echo "aplicado: $f ($(grep -c aws_session_token "$f") linha(s))"
done
python3 -m py_compile sebs/aws/config.py sebs/aws/aws.py sebs/aws/dynamodb.py sebs/aws/s3.py && echo compila-ok
git diff --stat
