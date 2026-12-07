#!/usr/bin/env python3
"""deploy_huawei.py - envia os ZIPs de dist/ para funcoes JA CRIADAS no FunctionGraph.

Usa PUT /v2/{project_id}/fgs/functions/{urn}/code (codigo em base64), a mesma autenticacao
do bench_huawei.py. Nao cria funcoes nem altera memoria/handler: so troca o codigo.

Variaveis de ambiente: HW_DOMAIN, HW_IAM_USER, HW_IAM_PASSWORD, HW_PROJECT_ID (e HW_REGION).

Exemplos:
  python3 scripts/deploy_huawei.py --only 501 210          # pagerank e thumbnailer (512 e 1024)
  python3 scripts/deploy_huawei.py --only 210 --memories 512
  python3 scripts/deploy_huawei.py --all
"""
import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench_huawei import FG_BASE, PROJECT_ID, obter_token, urn  # noqa: E402

# prefixo -> (nome do zip, prefixo do nome da funcao)
BENCHMARKS = {
    "110": ("110.dynamic-html", "sebs-110-dynamic-html"),
    "501": ("501.graph-pagerank", "sebs-501-graph-pagerank"),
    "210": ("210.thumbnailer", "sebs-210-thumbnailer"),
}


def enviar(token, funcao, zip_path):
    with open(zip_path, "rb") as f:
        bruto = f.read()
    corpo = {
        "code_type": "zip",
        "code_filename": os.path.basename(zip_path),
        "func_code": {"file": base64.b64encode(bruto).decode("ascii")},
    }
    url = "{}/{}/code".format(FG_BASE, urn(funcao))
    req = urllib.request.Request(
        url, data=json.dumps(corpo).encode(), method="PUT",
        headers={"Content-Type": "application/json", "X-Auth-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            resp = json.loads(r.read() or b"{}")
        print("OK   {:34s} {:6.1f} MB  code_size={}".format(
            funcao, len(bruto) / 1e6, resp.get("code_size", "?")))
        return True
    except urllib.error.HTTPError as e:
        print("ERRO {} -> HTTP {}: {}".format(funcao, e.code, e.read()[:300]))
        return False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--only", nargs="+", choices=list(BENCHMARKS), help="prefixos: 110 501 210")
    p.add_argument("--all", action="store_true")
    p.add_argument("--memories", nargs="+", type=int, default=[512, 1024])
    p.add_argument("--dist", default="dist")
    a = p.parse_args()
    if not PROJECT_ID:
        raise SystemExit("Defina HW_PROJECT_ID")
    if not (a.all or a.only):
        raise SystemExit("Use --only 501 210 ... ou --all")

    token = obter_token()
    ok = True
    for pref in (list(BENCHMARKS) if a.all else a.only):
        zip_nome, base = BENCHMARKS[pref]
        zip_path = os.path.join(a.dist, zip_nome + ".zip")
        if not os.path.exists(zip_path):
            raise SystemExit("ZIP nao encontrado: " + zip_path)
        for mem in a.memories:
            ok &= enviar(token, "{}-{}".format(base, mem), zip_path)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
