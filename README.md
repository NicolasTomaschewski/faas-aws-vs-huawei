# FaaS: AWS Lambda x Huawei FunctionGraph

Artefatos do artigo *Desempenho e Custo em FaaS: AWS Lambda versus Huawei FunctionGraph com a Suíte SeBS*,
de Nícolas Tomaschewski Lopes e Pedro Henrique Souza Tolentino.

Três benchmarks do [SeBS](https://github.com/spcl/serverless-benchmarks) (110.dynamic-html, 501.graph-pagerank
e 210.thumbnailer) × memória de 512 e 1024 MB × modos cold e warm × 5 execuções independentes, em cada provedor.
São 5.580 invocações no total, todas coletadas em 06/12/2026.

| | AWS Lambda | Huawei FunctionGraph |
|---|---|---|
| Região | us-east-1 | sa-brazil-1 (LA-Sao Paulo1) |
| Ferramenta | SeBS 1.2.1, experimento `perf-cost` | scripts próprios (`huawei/scripts`) com o mesmo código dos benchmarks |
| Runtime | Python 3.10, x86-64 | Python 3.10, x86-64 (dependências compiladas para 3.10 em `build_huawei.sh`) |
| Invocações | 3.600 | 1.980 |

## Estrutura

```
aws/        configuração do SeBS, scripts, payloads, dados/aws.csv e resultados brutos do SeBS (resultados-aws/)
huawei/     scripts de empacotamento, implantação e coleta; payloads; dados/huawei_dataset_1.csv
analise/    análise conjunta (analisar_conjunto.py), dados limpos e resultados (tabelas CSV e figuras)
artigo/     artigo em LaTeX (IEEEtran), refs.bib e figuras
```

Os detalhes de cada parte estão em `aws/NOTAS_AWS.md` e `analise/README.md`.

## Como reproduzir a análise

```
cd analise
pip install pandas scipy matplotlib
python3 analisar_conjunto.py        # gera resultados/ a partir de dados/
```

`analise/dados/huawei.csv` é uma cópia de `huawei/dados/huawei_dataset_1.csv` (as 5 execuções completas, 10:06–12:45 UTC).
O arquivo `huawei/dados/huawei.csv` traz uma coleta da tarde que não foi usada, porque a execução 5 do thumbnailer está incompleta.

## Como repetir a coleta

- **AWS:** instale o SeBS 1.2.1, copie `aws/perf_cost_aws.json` para `configs/` e rode `aws/scripts/rodar_aws.sh <execução>`.
  As credenciais vêm de um arquivo `aws.env`, que não faz parte do repositório.
- **Huawei:** `huawei/build_huawei.sh` empacota as funções, `huawei/scripts/deploy_huawei.py` as implanta e
  `huawei/scripts/coletar_huawei.sh <execução>` faz a coleta. As credenciais (`HW_DOMAIN`, `HW_IAM_USER`,
  `HW_IAM_PASSWORD` e `HW_PROJECT_ID`) são lidas de variáveis de ambiente.

Os pacotes `.zip` das funções (`dist/`) não estão no repositório, porque os scripts de empacotamento os geram de novo.

## Dados mascarados

Nos resultados brutos do SeBS, o ID da conta AWS foi trocado por `000000000000` e o identificador das Function URLs por `REMOVIDO`.
Esses recursos já foram removidos. Nenhum outro valor foi alterado.

## Referência principal

M. Copik et al., "SeBS: A Serverless Benchmark Suite for Function-as-a-Service Computing", Middleware '21, 2021.
