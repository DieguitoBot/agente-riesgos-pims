"""Orquesta SOLO Docker local efímero, sin puertos publicados ni volúmenes.

No monta docker.sock. No conecta redes existentes. No lee .env. No descarga modelos.
"""
import json
from pathlib import Path
import subprocess
import os
import shlex
import tempfile
import time
import uuid

RAIZ=Path(__file__).resolve().parents[2]
NOMBRE='riesgos-ensayo-'+uuid.uuid4().hex[:10]
POSTGRES=NOMBRE+'-pg'
WEB=NOMBRE+'-web'
WORKER=NOMBRE+'-worker'
POSTGRES_IMAGE='postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73'
TEMPORAL=None


def probar_exportacion():
    # Clientes PG17 del contenedor, instantánea de psycopg por socket sintético.
    # El wrapper solo ejecuta pg_dump, nunca monta el socket del daemon Docker.
    raiz=Path(TEMPORAL)
    binarios=raiz/'bin'; binarios.mkdir()
    wrapper=binarios/'pg_dump'
    comando=['docker','exec','--user',str(os.getuid())+':'+str(os.getgid()),'--env','PGDATABASE=pims_riesgos_experimental',
             '--env','PGUSER=postgres',POSTGRES,'pg_dump']
    wrapper.write_text('#!/bin/sh\nexec '+shlex.join(comando)+' "$@"\n')
    wrapper.chmod(0o700)
    credencial=raiz/'origen_dsn'
    credencial.write_text('host='+str(raiz/'socket')+' dbname=pims_riesgos_experimental user=postgres')
    credencial.chmod(0o600)
    entorno=os.environ.copy(); entorno['PATH']=str(binarios)+os.pathsep+entorno['PATH']
    python=os.getenv('PIMS_TEST_PYTHON',str(RAIZ/'agente_riesgos_pims_v3/.venv/bin/python'))
    subprocess.run([python,'-m','db.traslado','exportar','--credencial',str(credencial),
                    '--directorio',str(raiz/'exportacion')],
                   cwd=RAIZ/'agente_riesgos_pims_v3',env=entorno,check=True,capture_output=True,text=True)
    print('Exportador CLI con snapshot compartido y cliente PG17 real: aprobado.',flush=True)
    return str(raiz/'exportacion/historico.dump')


def docker(*args,input=None):
    return subprocess.run(['docker',*args],input=input,text=True,check=True,capture_output=True).stdout.strip()


def psql(texto,base='postgres'):
    return docker('exec','-i',POSTGRES,'psql','-X','-v','ON_ERROR_STOP=1','-U','postgres','-d',base,input=texto)


def prueba(operacion):
    salida=docker('run','--rm','--network',NOMBRE,'--cap-drop=ALL','--security-opt=no-new-privileges',
                  '--read-only','--tmpfs','/tmp:rw,nosuid,size=64m',
                  '--mount','type=bind,src='+str(RAIZ/'deploy/riesgos/ensayo_pg17.py')+',dst=/ensayo.py,readonly',
                  '--env','PYTHONPATH=/app','--entrypoint','python','pims-riesgos:ensayo','/ensayo.py',operacion)
    print(salida,flush=True)


def prueba_asincrono():
    salida=docker('run','--rm','--network',NOMBRE,'--cap-drop=ALL','--security-opt=no-new-privileges',
                  '--read-only','--tmpfs','/tmp:rw,nosuid,size=64m',
                  '--mount','type=bind,src='+str(RAIZ/'deploy/riesgos/ensayo_asincrono_pg17.py')+',dst=/ensayo_asincrono.py,readonly',
                  '--env','PYTHONPATH=/app','--entrypoint','python','pims-riesgos:ensayo','/ensayo_asincrono.py')
    print(salida,flush=True)


def comprobar_http():
    docker('run','--detach','--name',WEB,'--network',NOMBRE,'--network-alias','agente-riesgos',
           '--read-only','--tmpfs','/tmp:rw,nosuid,size=64m','--cap-drop=ALL',
           '--security-opt=no-new-privileges','--memory=512m','--cpus=0.5','--pids-limit=128',
           '--env','PIMS_ENTORNO=vps',
           '--env','PIMS_DATABASE_URL=host=pims-postgres port=5432 dbname=pims user=pims_riesgos_app',
           '--env','PIMS_SERVICE_TOKEN=token-sintetico-exclusivo-del-ensayo-000000000',
           '--env','OLLAMA_URL=http://ollama-riesgos:11434',
           'pims-riesgos:ensayo')
    docker('run','--detach','--name',WORKER,'--network',NOMBRE,
           '--read-only','--tmpfs','/tmp:rw,nosuid,size=64m','--cap-drop=ALL',
           '--security-opt=no-new-privileges','--memory=512m','--cpus=0.5','--pids-limit=64',
           '--env','PIMS_ENTORNO=vps',
           '--env','PIMS_DATABASE_URL=host=pims-postgres port=5432 dbname=pims user=pims_riesgos_app',
           '--env','OLLAMA_URL=http://ollama-riesgos:11434',
           '--env','PIMS_ASYNC_POLL_SEGUNDOS=0.2',
           'pims-riesgos:ensayo','python','-m','worker_riesgos')
    codigo='''import requests,time
s=requests.Session(); s.trust_env=False
url='http://agente-riesgos:8180'
for _ in range(40):
 try:
  assert s.get(url+'/health/live',timeout=2).status_code==200
  break
 except requests.RequestException: time.sleep(.2)
else: raise AssertionError('Gunicorn no inició')
assert s.get(url+'/api/experimento/evaluaciones',timeout=3).status_code==401
assert s.get(url+'/api/evaluaciones/asincronas',timeout=3).status_code==401
s.headers['Authorization']='Bearer token-sintetico-exclusivo-del-ensayo-000000000'
assert s.get(url+'/api/status',timeout=10).json()['ollama'] is False
ready=s.get(url+'/health/ready',timeout=10)
assert ready.status_code==503 and ready.json()['asincrono_disponible'] is True
assert s.post(url+'/api/evaluar',json={'descripcion':'x','probabilidad':9,'impacto':1},timeout=10).status_code==400
r=s.get(url+'/api/experimento/evaluaciones',timeout=5)
assert r.status_code==200 and len(r.json()['evaluaciones'])>=5
# Encolar trabajo asíncrono real hacia el worker independiente (sin Ollama debe terminar fallido ia_no_disponible).
post=s.post(url+'/api/evaluaciones/asincronas',
            json={'descripcion':'Acceso sin control a expedientes de prueba.','probabilidad':3,'impacto':4,'exigir_ia':True},
            headers={'Idempotency-Key':'http-worker-e2e-0001'},timeout=5)
assert post.status_code==202
tid=post.json()['trabajo_id']
for _ in range(40):
 g=s.get(url+'/api/evaluaciones/asincronas/'+tid,timeout=5).json()
 if g['estado']!='pendiente' and g['estado']!='en_curso':
  break
 time.sleep(.2)
assert g['estado']=='fallido' and g['codigo_error']=='ia_no_disponible' and g['resultado'] is None
print('Gunicorn + Worker HTTP: 200/202/400/401, readiness asincrono_disponible=True y trabajo procesado por worker independiente.')
'''
    def cliente():
        print(docker('run','--rm','--network',NOMBRE,'--entrypoint','python','pims-riesgos:ensayo','-c',codigo),flush=True)
    for _ in range(25):
        try:
            docker('exec',WORKER,'python','-m','worker_riesgos','--salud')
            break
        except subprocess.CalledProcessError:
            time.sleep(0.2)
    else:
        raise AssertionError('Worker independiente no reportó salud.')
    cliente()
    docker('restart',WEB)
    docker('restart',WORKER)
    for _ in range(25):
        try:
            docker('exec',WORKER,'python','-m','worker_riesgos','--salud')
            break
        except subprocess.CalledProcessError:
            time.sleep(0.2)
    cliente()
    print('Reinicio de servicio web y worker: datos, trabajos y reportes conservados en PostgreSQL.',flush=True)


def main():
    global TEMPORAL
    temporal=tempfile.TemporaryDirectory(prefix='riesgos-ensayo-export-')
    TEMPORAL=temporal.name
    Path(TEMPORAL).chmod(0o755)
    (Path(TEMPORAL)/'socket').mkdir(mode=0o777)
    (Path(TEMPORAL)/'socket').chmod(0o777)
    creado=False
    try:
        docker('network','create','--internal',NOMBRE); creado=True
        docker('run','--detach','--name',POSTGRES,'--network',NOMBRE,'--network-alias','pims-postgres',
               '--tmpfs','/var/lib/postgresql/data:rw,nosuid,size=512m',
               '--mount','type=bind,src='+TEMPORAL+',dst='+TEMPORAL,
               '--env','POSTGRES_HOST_AUTH_METHOD=trust',POSTGRES_IMAGE,
               'postgres','-c','unix_socket_directories=/var/run/postgresql,'+str(Path(TEMPORAL)/'socket'))
        for _ in range(60):
            try:
                docker('exec',POSTGRES,'pg_isready','-U','postgres'); break
            except subprocess.CalledProcessError:
                time.sleep(0.5)
        psql('''CREATE ROLE pims_experimental_app LOGIN;
CREATE ROLE pims_riesgos_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE pims_riesgos_mantenimiento LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE DATABASE pims_riesgos_experimental;
CREATE DATABASE pims_rehearsal;
CREATE DATABASE pims;
CREATE DATABASE pims_vacio OWNER pims_riesgos_mantenimiento;
''')
        prueba('sembrar')
        respaldo=probar_exportacion()
        docker('exec',POSTGRES,'pg_restore','-U','postgres','-d','pims_rehearsal','--no-owner','--no-acl',
               '--single-transaction','--exit-on-error',respaldo)
        prueba('comprobar')
        docker('exec',POSTGRES,'pg_dump','-U','postgres','-d','pims_rehearsal','-Fc','--no-owner','--no-acl',
               '--schema=riesgos','--file=/tmp/unificado.dump')
        psql('GRANT CREATE ON DATABASE pims TO pims_riesgos_mantenimiento;')
        docker('exec',POSTGRES,'pg_restore','-U','postgres','--role=pims_riesgos_mantenimiento','-d','pims',
               '--no-owner','--no-acl','--single-transaction','--exit-on-error','/tmp/unificado.dump')
        psql('REVOKE CREATE ON DATABASE pims FROM pims_riesgos_mantenimiento;')
        prueba('validar'); prueba('ddl'); prueba_asincrono()
        comprobar_http()
        version=docker('exec',POSTGRES,'psql','-U','postgres','-Atc','SHOW server_version')
        print(json.dumps({'postgres':version,'resultado':'aprobado','origen':'sintetico','red':'efimera interna','puertos_publicados':False}))
    finally:
        # Solo recursos creados por esta ejecución, sin -v y sin borrar volúmenes.
        if creado:
            subprocess.run(['docker','rm','--force',WORKER],capture_output=True)
            subprocess.run(['docker','rm','--force',WEB],capture_output=True)
            subprocess.run(['docker','rm','--force',POSTGRES],capture_output=True)
            subprocess.run(['docker','network','rm',NOMBRE],capture_output=True)
        temporal.cleanup()


if __name__=='__main__':
    try:
        main()
    except subprocess.CalledProcessError as exc:
        print(exc.stdout or '')
        print(exc.stderr or '')  # Ensayo exclusivamente sintético, sin secretos.
        raise SystemExit(exc.returncode)
