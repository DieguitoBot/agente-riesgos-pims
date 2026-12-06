"""Ejecutar con el Python del orquestador. Solo lectura del commit aprobado.

Transporte sintético: no llama al VPS, no carga su .env, no inicia su aplicación.
"""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode=True
from unittest.mock import patch
from uuid import uuid4

import httpx

COMMIT='53d072051cdf8cc97b38f5f7a1dcc90b350f2b24'


async def comprobar(raiz):
    sys.path.insert(0,str(raiz))
    with patch('dotenv.load_dotenv'):
        from app.adapters import ejecutar_http
        from app.tracing import trace
    identidad={k:str(uuid4()) for k in ('request_id','correlation_id','execution_id')}
    trace.set(identidad)
    llamadas=[]
    respuesta={'puntaje':12,'nivel':'Alto','experimento_id':str(uuid4()),'fuentes_rag':[]}
    async def handler(request):
        llamadas.append(request)
        assert request.url.path=='/api/evaluar'
        assert request.headers['Authorization']=='Bearer credencial-sintetica-solo-contrato'
        assert request.headers['X-Correlation-ID']==identidad['correlation_id']
        return httpx.Response(200,json=respuesta)
    entrada={'descripcion':'Escenario ficticio con permisos excesivos.','probabilidad':3,'impacto':4}
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as cliente:
        resultado=await ejecutar_http('riesgos',entrada,cliente)
        assert resultado.estado=='completado'
        assert resultado.resultado['puntaje']==12
        assert resultado.contrato['correlation_id']==identidad['correlation_id']
        assert len(llamadas)==1
    for codigo in (400,401,429,503,302):
        contador=[]
        def fallo(request):
            contador.append(1)
            return httpx.Response(codigo,headers={'Location':'http://otro.test'},json={'error':'sintetico'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(fallo)) as cliente:
            resultado=await ejecutar_http('riesgos',entrada,cliente)
            assert resultado.estado!='completado' and len(contador)==1
    contador=[]
    def timeout(request):
        contador.append(1)
        raise httpx.ReadTimeout('timeout sintetico',request=request)
    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout)) as cliente:
        resultado=await ejecutar_http('riesgos',entrada,cliente)
        assert resultado.estado=='error' and len(contador)==1
    for contenido in (b'no json',b'{"error":"fallo"}',b'{"invalido":true}',b'x'*2_000_001):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,content=contenido))) as cliente:
            resultado=await ejecutar_http('riesgos',entrada,cliente)
            assert resultado.estado!='completado'
    print('Adaptador legacy real en '+COMMIT+': Bearer, ruta, RiskOutput, UUID, errores, timeout, sin redirect/retry y limite 2 MB: aprobado (transporte sintetico).')


if __name__=='__main__':
    raiz=Path(sys.argv[1]).resolve()
    actual=subprocess.run(['git','-C',str(raiz),'rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
    if actual!=COMMIT:
        raise SystemExit('La copia del orquestador no coincide con el commit aprobado.')
    estado=subprocess.run(['git','-C',str(raiz),'status','--porcelain','--','app','config'],capture_output=True,text=True,check=True).stdout
    if estado:
        raise SystemExit('Código/registro del orquestador con cambios locales: no acreditar contrato del commit.')
    entorno={'PIMS_ENV':'production','PIMS_ALLOWED_HOSTS':'agente-riesgos',
             'RIESGOS_URL':'http://agente-riesgos:8180','RIESGOS_TOKEN':'credencial-sintetica-solo-contrato',
             'PIMS_REGISTRY_FILE':str(raiz/'config/agents.json')}
    with patch.dict(os.environ,entorno,clear=True):
        asyncio.run(comprobar(raiz))
