# handler.py - wrapper do Huawei FunctionGraph (runtime Python 3.10, funcao de evento)
# Mesmo papel do wrapper da AWS no SeBS: chama function.handler(), mede o tempo
# dentro da funcao e marca se a instancia era fria.
#
# Diferenca para o Alibaba: aqui a funcao e chamada pela API de invocacao sincrona
# (sem APIG), entao o "event" ja chega como dict com o payload do benchmark.
# Se algum dia chegar por um gatilho APIG, o bloco de compatibilidade abaixo decodifica o body.
import base64
import json
import os
import time
import uuid

from function import function  # pasta function/ com o function.py do SeBS

COLD = True  # vira False depois da primeira invocacao desta instancia
CONTAINER_ID = str(uuid.uuid4())  # identifica a instancia que atendeu


def _chamar(obj, *nomes):
    """Tenta cada nome de metodo/atributo do context e devolve o primeiro que existir."""
    for n in nomes:
        v = getattr(obj, n, None)
        if v is not None:
            return v() if callable(v) else v
    return ""


def handler(event, context):
    global COLD
    begin = time.time()

    if isinstance(event, (str, bytes)):
        event = json.loads(event)

    # compatibilidade com gatilho APIG (body em base64 por padrao)
    if isinstance(event, dict) and "requestContext" in event and "body" in event:
        body = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode("utf-8")
        event = json.loads(body)

    # credenciais temporarias da agency (usadas pelo storage.py do thumbnailer)
    ak = _chamar(context, "getSecurityAccessKey", "getAccessKey")
    sk = _chamar(context, "getSecuritySecretKey", "getSecretKey")
    st = _chamar(context, "getSecurityToken", "getToken")
    if ak:
        os.environ["OBS_AK"], os.environ["OBS_SK"], os.environ["OBS_TOKEN"] = ak, sk, st

    ret = function.handler(event)
    end = time.time()

    is_cold = COLD
    COLD = False
    return {
        "begin": begin,
        "end": end,
        "exec_time_us": int((end - begin) * 1_000_000),
        "is_cold": is_cold,
        "container_id": CONTAINER_ID,
        "request_id": _chamar(context, "getRequestID", "request_id"),
        "result": ret,
    }
