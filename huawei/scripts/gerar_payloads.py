#!/usr/bin/env python3
"""gerar_payloads.py - gera payloads/<benchmark>.json chamando generate_input() do SeBS.

Uso (na raiz do projeto):
  python3 scripts/gerar_payloads.py --bucket NOME_DO_BUCKET_OBS

- Os dois primeiros benchmarks nao usam bucket; o thumbnailer recebe o nome do bucket OBS
  (para o Huawei). Para a AWS o SeBS monta o proprio payload; use este arquivo so como
  referencia dos parametros (key, width, height), que devem ser iguais nos dois provedores.
- O thumbnailer precisa da imagem em --data-dir (baixada pelo SeBS no teste da AWS, em
  ~/.sebs/benchmarks-data/200.multimedia/210.thumbnailer). A chave gerada e o nome do arquivo:
  envie essa imagem ao bucket OBS na pasta de entrada indicada no payload.
- CONFERIR: a assinatura de generate_input pode variar com a versao do SeBS.
"""
import argparse
import importlib.util
import json
import os

BENCHMARKS = {
    "110.dynamic-html": "100.webapps/110.dynamic-html",
    "501.graph-pagerank": "500.scientific/501.graph-pagerank",
    "210.thumbnailer": "200.multimedia/210.thumbnailer",
}


def carregar_input(caminho):
    spec = importlib.util.spec_from_file_location("input_mod", caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sebs", default="serverless-benchmarks/benchmarks")
    p.add_argument("--bucket", default="meu-bucket-obs")
    p.add_argument("--size", default="small")
    p.add_argument("--data-root",
                   default=os.path.expanduser("~/.sebs/benchmarks-data"))
    p.add_argument("--outdir", default="payloads")
    a = p.parse_args()

    os.makedirs(a.outdir, exist_ok=True)
    for nome, pasta in BENCHMARKS.items():
        data_dir = os.path.join(a.data_root, pasta.split("/")[0], nome)
        if not os.path.isdir(data_dir):
            data_dir = os.path.join(a.data_root, pasta)  # tentativa alternativa
        try:
            mod = carregar_input(os.path.join(a.sebs, pasta, "input.py"))
            cfg = mod.generate_input(
                data_dir, a.size, a.bucket, ["input"], ["output"],
                lambda *args, **kw: None,  # upload_func: nao envia nada
                None,                       # nosql_func
            )
        except Exception as e:
            print(f"[{nome}] falhou: {e!r}  (confira data_dir={data_dir} e a assinatura de generate_input)")
            continue
        caminho = os.path.join(a.outdir, nome + ".json")
        with open(caminho, "w") as f:
            json.dump(cfg, f, indent=2)
        print(f"[{nome}] -> {caminho}: {json.dumps(cfg)}")


if __name__ == "__main__":
    main()
