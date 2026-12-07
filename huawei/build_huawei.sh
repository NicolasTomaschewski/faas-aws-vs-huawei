#!/usr/bin/env bash
# build_huawei.sh - monta os 3 pacotes ZIP (um por benchmark) para o Huawei FunctionGraph.
# As funcoes de 512 e 1024 MB usam o MESMO zip; a memoria e configurada no console.
#
# Uso (na raiz do projeto, onde estao scripts/ e o clone do SeBS):
#   . venv/bin/activate
#   bash scripts/build_huawei.sh
set -euo pipefail

SEBS=serverless-benchmarks/benchmarks

montar_pacote() {
  local NAME="$1" DIR="$2"
  local B="build/$NAME"
  echo "=== $NAME ==="
  rm -rf "$B"
  mkdir -p "$B/function"
  cp -r "$SEBS/$DIR/python/"* "$B/function/"
  touch "$B/function/__init__.py"
  cp scripts/handler.py "$B/handler.py"

  # dependencias (compiladas para Linux x86_64 / Python 3.10).
  # O SeBS pode ter requirements.txt.3.10 (por versao) e/ou requirements.txt
  local REQ=""
  for cand in "$B/function/requirements.txt.3.10" "$B/function/requirements.txt"; do
    if [ -f "$cand" ]; then REQ="$cand"; break; fi
  done
  if [ -n "$REQ" ]; then
    echo "instalando dependencias de $(basename "$REQ")"
    pip install -r "$REQ" -t "$B" \
      --platform manylinux2014_x86_64 --only-binary=:all: --python-version 3.10
  else
    echo "AVISO: nenhum arquivo requirements encontrado em $B/function:"
    ls "$B/function"
  fi

  # thumbnailer: storage em OBS + SDK do OBS
  if [ "$NAME" = "210.thumbnailer" ]; then
    cp scripts/storage.py "$B/function/storage.py"
    # O esdk-obs-python depende de pycryptodome, requests e crcmod.
    # SDK sem dependencias; pycryptodome/requests como wheels de Linux x86_64.
    pip install esdk-obs-python --no-deps -t "$B"
    pip install pycryptodome requests -t "$B" \
      --platform manylinux2014_x86_64 --only-binary=:all: --python-version 3.10
    # crcmod so tem codigo-fonte (sem wheel): copia o pacote Python puro, sem compilar
    # (ele usa a versao em Python quando a extensao em C nao existe).
    CRC_TMP=$(mktemp -d)
    pip download crcmod==1.7 --no-deps --no-binary :all: -d "$CRC_TMP" -q
    tar -xzf "$CRC_TMP"/crcmod-1.7.tar.gz -C "$CRC_TMP"
    cp -r "$CRC_TMP"/crcmod-1.7/python3/crcmod "$B/crcmod"
    rm -rf "$CRC_TMP"
  fi

  rm -f "dist/$NAME.zip"
  (cd "$B" && zip -qr "../../dist/$NAME.zip" .)
  echo "$NAME: $(du -h "dist/$NAME.zip" | cut -f1)  (limite do console: 40 MB)"
}

mkdir -p build dist
montar_pacote 110.dynamic-html   100.webapps/110.dynamic-html
montar_pacote 501.graph-pagerank 500.scientific/501.graph-pagerank
montar_pacote 210.thumbnailer    200.multimedia/210.thumbnailer