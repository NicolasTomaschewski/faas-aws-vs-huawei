# storage.py - versao OBS (Huawei Cloud) do modulo de armazenamento do SeBS.
# Compare com benchmarks/wrappers/aws/python/storage.py e mantenha os MESMOS
# nomes de classe e metodos que o function.py do benchmark chama.
#
# Requer esdk-obs-python (e suas dependencias) dentro do zip; ver build_huawei.sh.
# As credenciais temporarias vem da agency da funcao e sao colocadas em os.environ
# pelo handler.py a cada invocacao (OBS_AK, OBS_SK, OBS_TOKEN).
#
# IMPORTANTE: o function.py do thumbnailer chama storage.get_instance() ao ser IMPORTADO,
# antes de qualquer invocacao. Por isso o cliente OBS so e criado no primeiro uso (lazy).
import io
import os
import uuid

from obs import ObsClient


class storage:
    instance = None

    def __init__(self):
        self._client = None
        self._chave = None

    def _c(self):
        ak = os.environ.get("OBS_AK")
        if not ak:
            raise RuntimeError(
                "OBS_AK ausente: a funcao nao recebeu credenciais da agency. "
                "Associe uma agency com acesso ao OBS em Configuration > Permissions."
            )
        chave = (ak, os.environ.get("OBS_TOKEN"))
        if self._client is None or self._chave != chave:  # renova se o token mudou
            self._client = ObsClient(
                access_key_id=ak,
                secret_access_key=os.environ["OBS_SK"],
                security_token=os.environ.get("OBS_TOKEN") or None,
                server=os.environ.get("OBS_ENDPOINT", "https://obs.sa-brazil-1.myhuaweicloud.com"),
            )
            self._chave = chave
        return self._client

    @staticmethod
    def unique_name(name):
        base, ext = os.path.splitext(name)
        return "{}.{}{}".format(base, str(uuid.uuid4()).split("-")[0], ext)

    @staticmethod
    def _ok(resp, op):
        if resp.status >= 300:
            raise RuntimeError("OBS {} falhou: {} {}".format(op, resp.status, resp.errorMessage))
        return resp

    def upload(self, bucket, file, filepath):
        key = storage.unique_name(file)
        self._ok(self._c().putFile(bucket, key, filepath), "putFile")
        return key

    def download(self, bucket, file, filepath):
        self._ok(self._c().getObject(bucket, file, downloadPath=filepath), "getObject")

    def upload_stream(self, bucket, file, data):
        key = storage.unique_name(file)
        if isinstance(data, io.BytesIO):
            data = data.getvalue()
        self._ok(self._c().putContent(bucket, key, content=data), "putContent")
        return key

    def download_stream(self, bucket, file):
        resp = self._ok(self._c().getObject(bucket, file, loadStreamInMemory=True), "getObject")
        return resp.body.buffer

    @staticmethod
    def get_instance():
        if storage.instance is None:
            storage.instance = storage()
        return storage.instance
