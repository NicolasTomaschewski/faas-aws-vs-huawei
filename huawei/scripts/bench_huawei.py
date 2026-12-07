#!/usr/bin/env python3
"""bench_huawei.py - invoca uma funcao do Huawei FunctionGraph e grava uma linha por invocacao.

Invoca pela API de invocacao sincrona (POST /v2/{project_id}/fgs/functions/{urn}/invocations),
sem APIG. O body enviado e o proprio payload do benchmark (vira o "event" da funcao).

Variaveis de ambiente (NUNCA colocar em arquivo do repositorio):
  HW_DOMAIN       nome da conta (domain) do usuario IAM
  HW_IAM_USER     usuario IAM
  HW_IAM_PASSWORD senha do usuario IAM
  HW_PROJECT_ID   ID do projeto da regiao (Minhas credenciais > Projetos)
Opcional: HW_REGION (padrao sa-brazil-1)

Exemplos:
  # warm: 2 lotes de aquecimento descartados + 55 invocacoes em lotes de 10
  python3 bench_huawei.py --function sebs-110-dynamic-html-512 \
      --payload payloads/110.dynamic-html.json --benchmark 110.dynamic-html \
      --memory 512 --mode warm --run 1 --invocations 55 --concurrency 10 --out dados/huawei.csv
  # cold: antes de cada invocacao, altera a configuracao da funcao (novas instancias)
  python3 bench_huawei.py ... --mode cold --invocations 11 --concurrency 1
"""
import argparse
import csv
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

REGION = os.environ.get("HW_REGION", "sa-brazil-1")
PROJECT_ID = os.environ.get("HW_PROJECT_ID", "")
IAM_URL = "https://iam.{}.myhuaweicloud.com/v3/auth/tokens".format(REGION)
FG_BASE = "https://functiongraph.{}.myhuaweicloud.com/v2/{}/fgs/functions".format(REGION, PROJECT_ID)

CAMPOS = [
    "provider", "benchmark", "memory_mb", "mode", "run", "invocation",
    "timestamp_utc", "client_time_us", "exec_time_us", "is_cold",
    "container_id", "request_id", "billing_duration_ms", "memory_used_mb",
    "http_status", "error",
]


def obter_token():
    """Token IAM (valido por 24 h). Obtido uma vez por execucao do script, fora da medicao."""
    corpo = {"auth": {
        "identity": {"methods": ["password"], "password": {"user": {
            "name": os.environ["HW_IAM_USER"],
            "password": os.environ["HW_IAM_PASSWORD"],
            "domain": {"name": os.environ["HW_DOMAIN"]}}}},
        "scope": {"project": {"name": REGION}}}}
    req = urllib.request.Request(IAM_URL, data=json.dumps(corpo).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.headers["X-Subject-Token"]


def urn(nome):
    return "urn:fss:{}:{}:function:default:{}:latest".format(REGION, PROJECT_ID, nome)


def invocar(nome, token, payload):
    url = "{}/{}/invocations".format(FG_BASE, urn(nome))
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "X-Auth-Token": token})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            corpo = resp.read()
            status = resp.status
            cab = resp.headers
        t1 = time.perf_counter()
        externo = json.loads(corpo)
        # a API pode devolver {"result": "<json string>"} (v1) ou o proprio resultado (v0)
        if isinstance(externo, dict) and "result" in externo and "exec_time_us" not in externo:
            r = externo["result"]
            r = json.loads(r) if isinstance(r, str) else r
        else:
            r = externo
        resumo = {}
        try:
            resumo = json.loads(cab.get("X-Cff-Invoke-Summary", "") or "{}")
        except ValueError:
            pass
        erro = ""
        if str(cab.get("X-Is-Func-Err", "")).lower() in ("true", "1") or "exec_time_us" not in r:
            erro = "erro na funcao: " + json.dumps(r)[:150]
        return {
            "client_time_us": int((t1 - t0) * 1_000_000),
            "exec_time_us": r.get("exec_time_us", ""),
            "is_cold": r.get("is_cold", ""),
            "container_id": r.get("container_id", ""),
            "request_id": r.get("request_id", "") or cab.get("X-Cff-Request-Id", ""),
            "billing_duration_ms": resumo.get("billingDuration", ""),
            "memory_used_mb": resumo.get("memoryUsed", ""),
            "http_status": status, "error": erro,
        }
    except Exception as e:  # registra a falha em vez de parar o experimento
        t1 = time.perf_counter()
        return {
            "client_time_us": int((t1 - t0) * 1_000_000),
            "exec_time_us": "", "is_cold": "", "container_id": "", "request_id": "",
            "billing_duration_ms": "", "memory_used_mb": "",
            "http_status": getattr(e, "code", ""), "error": str(e)[:200],
        }


def forcar_cold(nome, token):
    """Muda a configuracao da funcao (variavel de usuario) para o FunctionGraph usar instancias novas.
    CONFERIR na primeira execucao: campos exigidos pelo PUT .../config nesta versao da API."""
    url = "{}/{}/config".format(FG_BASE, urn(nome))
    h = {"Content-Type": "application/json", "X-Auth-Token": token}

    def chamar(metodo, dados=None):
        req = urllib.request.Request(url, data=dados, headers=h, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise SystemExit("forcar_cold: {} {} -> HTTP {}: {}".format(
                metodo, url.split("/v2/")[1][:60], e.code, e.read()[:400]))

    cfg = json.loads(chamar("GET"))
    campos = ("func_name", "runtime", "timeout", "handler", "memory_size", "cpu",
              "code_type", "xrole", "app_xrole", "enterprise_project_id")
    corpo = {k: cfg[k] for k in campos if cfg.get(k) not in (None, "")}
    corpo["user_data"] = json.dumps({"COLD_TOKEN": str(uuid.uuid4())})
    chamar("PUT", json.dumps(corpo).encode())
    time.sleep(5)  # tempo para a nova configuracao valer


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--function", required=True, help="nome da funcao no FunctionGraph")
    p.add_argument("--payload", required=True, help="JSON com o mesmo input usado pelo SeBS")
    p.add_argument("--benchmark", required=True)
    p.add_argument("--memory", type=int, required=True)
    p.add_argument("--mode", choices=["cold", "warm"], required=True)
    p.add_argument("--run", type=int, required=True, help="numero da execucao independente (1..5)")
    p.add_argument("--invocations", type=int, default=55)
    p.add_argument("--concurrency", type=int, default=10)
    p.add_argument("--out", required=True)
    a = p.parse_args()

    if not PROJECT_ID:
        raise SystemExit("Defina HW_PROJECT_ID")
    with open(a.payload) as f:
        payload = json.load(f)
    token = obter_token()

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    novo = not os.path.exists(a.out)
    with open(a.out, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        if novo:
            w.writeheader()

        def gravar(i, r):
            linha = {"provider": "huawei", "benchmark": a.benchmark, "memory_mb": a.memory,
                     "mode": a.mode, "run": a.run, "invocation": i,
                     "timestamp_utc": datetime.now(timezone.utc).isoformat()}
            linha.update(r)
            w.writerow(linha)

        if a.mode == "warm":
            i = 0
            with ThreadPoolExecutor(max_workers=a.concurrency) as ex:
                for _ in range(2):  # aquecimento descartado
                    list(ex.map(lambda _: invocar(a.function, token, payload), range(a.concurrency)))
                while i < a.invocations:
                    lote = min(a.concurrency, a.invocations - i)
                    for r in ex.map(lambda _: invocar(a.function, token, payload), range(lote)):
                        i += 1
                        gravar(i, r)
        else:
            for i in range(1, a.invocations + 1):
                forcar_cold(a.function, token)
                gravar(i, invocar(a.function, token, payload))
    print("ok:", a.out)


if __name__ == "__main__":
    main()
