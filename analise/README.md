# Analise conjunta AWS Lambda x Huawei FunctionGraph

Somente dados ja coletados; nenhuma coleta nova.

## Como rodar
```
python3 reconstruir_aws.py <pasta resultados-aws do SeBS> dados/aws.csv   # opcional, ja feito
python3 analisar_conjunto.py                                              # gera resultados/
```
Requer pandas, scipy, matplotlib.

## Dados de entrada
| Arquivo | Origem | Linhas |
|---|---|---|
| dados/aws.csv | result.csv do SeBS 1.2.1 (5 execucoes), com tempo faturado = ceil(provider_time) | 3.600 |
| dados/huawei.csv | huawei_dataset_1.csv (5 execucoes completas, 10:06-12:45 UTC) | 1.980 |

O huawei.csv da tarde (15:14-16:10 UTC) nao foi usado: a execucao 5 do thumbnailer esta incompleta
e os numeros de execucao coincidiriam com o dataset_1.

## Decisoes de limpeza
1. Taxa de erros calculada antes de qualquer filtro (AWS 0/3600; Huawei 2/1980).
2. Descartadas invocacoes com erro e do tipo errado (cold que veio warm e vice-versa),
   mesma regra do SeBS: AWS 0 descartes; Huawei 93 (2 erros + 91 tipo errado, ~4,7%).
3. 210.thumbnailer NAO e comparado entre provedores: as imagens de entrada sao diferentes
   (AWS: imagem do SeBS; Huawei: faas-diargam.jpg). Vale apenas dentro de cada provedor.
4. exec_time so e comparado entre provedores no modo warm. O wrapper do SeBS na AWS importa
   o codigo da funcao dentro do trecho cronometrado; o da Huawei importa antes. No cold o
   exec_time da AWS inclui a importacao (ex.: dynamic-html 247 ms x 3,6 ms), no warm nao.
5. Cold start = mediana(client cold) - mediana(client warm) por provedor e execucao.
   Rede e regiao aparecem nos dois termos e se cancelam; por isso e comparavel entre provedores.
6. client_time (latencia ponta a ponta) e apenas descritivo: regioes diferentes
   (AWS us-east-1 via Function URL; Huawei sa-brazil-1 via API de invocacao).

## Estatistica
- Por execucao: mediana, p95 e CV. Entre as 5 execucoes: media das medianas, DP e IC 95% (t).
- AWS x Huawei: Wilcoxon rank-sum (= Mann-Whitney U), bicaudal, correcao de Holm.
- Tamanho do efeito: razao entre medianas.

## Saidas (resultados/)
qualidade.csv, resumo.csv, cold_start.csv, testes.csv, fatores.csv, custos.csv, hipoteses.csv,
fig_exec_warm.png, fig_cold_start.png, saida.txt (resumo impresso).

## Precos usados (custo por 1 milhao de requisicoes)
| Provedor | Regiao | Requisicoes | Computacao | Fonte |
|---|---|---|---|---|
| AWS Lambda | us-east-1 (x86) | US$ 0,20 / 1M | US$ 0,0000166667 / GB-s | aws.amazon.com/lambda/pricing |
| Huawei FunctionGraph | LA-Sao Paulo1 (sa-brazil-1) | US$ 0,20 / 1M | US$ 0,00001667 / GB-s | calculadora oficial da Huawei Cloud, consultada em 06/12/2026 |

- Custo = req + GB-s, com GB-s = memoria configurada (GB) x tempo faturado (s). Free tier ignorado.
- AWS fatura em 1 ms. A Huawei fatura por ms no billing_duration do dataset, mas a granularidade
  oficial historica era 100 ms; por isso custos.csv traz os dois cenarios para a Huawei
  (usd_por_milhao e usd_por_milhao_arred_100ms).
- Disco temporario da Huawei (US$ 0,0000000586/GB-s) nao incluido: desprezivel.
- Limitacao: a AWS passou a cobrar a fase INIT em 2025 e o provider_time do SeBS nao a inclui,
  entao o custo cold da AWS pode estar subestimado.

## Resultado das hipoteses (resultados/hipoteses.csv)
- H1 (Lambda tem menor exec_time warm): refutada no dynamic-html (Huawei mais rapida),
  confirmada no graph-pagerank (AWS 3,3x / 2,4x mais rapida). p_holm < 1e-14 em todos.
- H2 (mais memoria reduz o cold start): vale para os 3 benchmarks na AWS (-27% a -47%);
  na Huawei so no graph-pagerank.
- H3 (memoria pesa mais no custo que o provedor): refutada nos 2 benchmarks comparaveis,
  cold e warm. Variacao por provedor 1,14x-4,81x contra 1,08x-1,31x por memoria.

## Ameacas a validade a registrar
Regioes diferentes; caminho de invocacao diferente; todas as execucoes no mesmo dia;
cold com 60 amostras/execucao na AWS e 11 na Huawei; concorrencia fixa em 10;
thumbnailer com entradas diferentes; wrappers diferentes no cold.
