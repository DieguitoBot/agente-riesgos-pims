"""Arranque real del motor oficial sin modelos, sin puertos y sin volúmenes."""
import json
import subprocess
import time
import uuid

IMAGEN='ollama/ollama:0.40.21@sha256:0d86bde2e2f8bb0fd4798d233811601dead1f662d72164283f77e73ba1530fae'
NOMBRE='riesgos-ollama-ensayo-'+uuid.uuid4().hex[:10]


def docker(*args):
    return subprocess.run(['docker',*args],capture_output=True,text=True,check=True).stdout.strip()


def main():
    creada=False
    try:
        docker('network','create','--internal',NOMBRE); creada=True
        docker('run','--pull=never','--detach','--name',NOMBRE,'--network',NOMBRE,'--network-alias','ollama-riesgos',
               '--user','10819:10819','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
               '--tmpfs','/models:rw,nosuid,uid=10819,gid=10819,mode=0700,size=64m',
               '--tmpfs','/tmp:rw,nosuid,size=128m','--memory=8g','--cpus=4','--pids-limit=256',
               '--env','HOME=/models','--env','OLLAMA_MODELS=/models','--env','OLLAMA_HOST=0.0.0.0:11434',
               '--env','OLLAMA_NO_CLOUD=1','--env','OLLAMA_NUM_PARALLEL=1','--env','OLLAMA_MAX_LOADED_MODELS=1',
               '--env','OLLAMA_MAX_QUEUE=1',IMAGEN)
        for _ in range(60):
            try:
                docker('exec',NOMBRE,'ollama','list'); break
            except subprocess.CalledProcessError:
                time.sleep(.5)
        else:
            raise RuntimeError('El motor no inició.')
        configuracion=json.loads(docker('inspect',NOMBRE))[0]
        assert configuracion['Config']['User']=='10819:10819'
        assert set(configuracion['NetworkSettings']['Networks'])=={NOMBRE}
        assert not any(configuracion['NetworkSettings']['Ports'].values())
        codigo='''import requests
from llm.ollama_client import consultar_estado
from rag.embeddings import generar_embeddings
s=requests.Session();s.trust_env=False
url='http://ollama-riesgos:11434'
assert s.get(url+'/api/tags',timeout=5).json()['models']==[]
assert consultar_estado()['ollama'] is False
try: generar_embeddings(['Documento ficticio'])
except requests.HTTPError as e: assert e.response.status_code==404
else: raise AssertionError('No debe existir modelo de embeddings')
assert s.get(url+'/api/tags',timeout=5).json()['models']==[]
assert s.get(url+'/api/ps',timeout=5).json()['models']==[]
print('Ollama real: UID 10819, red interna, sin puertos; tags/estado/404 embeddings sin descargar modelos: aprobado.')
'''
        print(docker('run','--rm','--network',NOMBRE,'--read-only','--cap-drop=ALL',
                     '--env','PIMS_ENTORNO=vps','--env','OLLAMA_URL=http://ollama-riesgos:11434',
                     '--env','RAG_OLLAMA_URL=http://ollama-riesgos:11434',
                     '--entrypoint','python','pims-riesgos:ensayo','-c',codigo))
    finally:
        if creada:
            subprocess.run(['docker','rm','--force',NOMBRE],capture_output=True)
            subprocess.run(['docker','network','rm',NOMBRE],capture_output=True)


if __name__=='__main__':
    main()
