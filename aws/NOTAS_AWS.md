# Parte A (AWS) - notas de execucao

## Ambiente
- Cliente: Windows 11 + WSL Ubuntu 24.04, Python 3.12 (cliente), Docker 29.9.3
- SeBS 1.2.1 (clone local, commit a7181a55), runtime das funcoes: Python 3.10, x64, us-east-1
- Execucoes 1 a 5 em 06/12/2026 (horarios em dados/caderno.log), 720 invocacoes cada
- Total: 3.600 invocacoes em dados/aws.csv, 0 invocacoes do tipo errado

## Diferencas em relacao ao guia
1. configs/perf_cost_aws.json ganhou "architecture": "x64" e "system_variant": "package".
2. O SeBS 1.2.1 grava 60 invocacoes por cenario (lotes de 10), nao 55.
3. O result.csv nao tem a coluna "benchmark": scripts/converter_sebs.py tira o nome do caminho.
4. Comando de limpeza correto: `sebs resources cleanup` (o guia diz `sebs resource clean`).
5. O input nao fica no experiments.json; payloads/ foi montado a partir do generate_input
   de cada input.py (Conferir da A4).
6. scripts/patch_session_token.sh altera o SeBS para repassar AWS_SESSION_TOKEN ao boto3.
   So e necessario com credenciais temporarias (ex.: AWS Academy); sem token nao muda nada.

## Observacoes para o artigo
- client_time warm fica em 650-1000 ms mesmo com exec_time de ~3 ms: rede e conexao nova
  do cliente (Brasil) ate us-east-1. Usar exec_time na comparacao principal (ameacas a validade).
- As 5 execucoes rodaram no mesmo dia, entre 15:32 e 18:08 UTC: independencia temporal limitada.
- Thumbnailer: bucket S3 sebs-benchmarks-c4dbd6f8, prefixos 210.thumbnailer-0-input/-output,
  imagem 6_astronomy-desktop-wallpaper-evening-1624438.jpg (payloads/210.thumbnailer.aws.json).

## Scripts
- scripts/rodar_aws.sh <run>   uma execucao completa (A5 + A6); BENCHS="..." para so algumas funcoes
- scripts/resumo_aws.sh        tabela de medianas por execucao
- scripts/teste_a4.sh <bench>  teste rapido (A4)
- aws.env                      le as chaves de ~/.aws/credentials (nao versionar)
