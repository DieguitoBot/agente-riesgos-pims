"""Datos sintéticos y verificaciones reales. Solo dentro de la red efímera del ensayo."""
import json
import os
from pathlib import Path
import sys
import uuid

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from db.traslado import convertir, inventariar
from db.vps import inicializar, permisos


def abrir(base, usuario='postgres'):
    return psycopg.connect(host='pims-postgres', dbname=base, user=usuario)


def sembrar():
    with abrir('pims_riesgos_experimental') as con:
        con.execute(Path('/app/db/schema.sql').read_text())
        con.execute(Path('/app/db/experimento.sql').read_text())
        con.execute('CREATE POLICY lectura_v3 ON pims_riesgos.documentos FOR SELECT TO pims_experimental_app USING (true)')
        con.execute('CREATE POLICY lectura_v3 ON pims_riesgos.fragmentos FOR SELECT TO pims_experimental_app USING (true)')
        con.execute('CREATE POLICY lectura_v3 ON pims_riesgos.versiones_documentales FOR SELECT TO pims_experimental_app USING (true)')
        original=b'Fuente ficticia para ensayo sin normativa privada.'
        import hashlib
        huella=hashlib.sha256(original).hexdigest()
        doc=con.execute('''INSERT INTO pims_riesgos.documentos(clave,categoria,titulo,sha256,contenido,original,metadatos)
            VALUES ('ficticio.md','proyecto','Ficticio',%s,%s,%s,%s) RETURNING id''',
            (huella,original.decode(),original,Jsonb({'version':'ensayo','aprobacion':'pendiente'}))).fetchone()[0]
        datos={'texto':original.decode(),'archivo':'ficticio.md','fragmento':1,'pagina':None}
        con.execute('''INSERT INTO pims_riesgos.fragmentos(documento_id,tipo,codigo,datos,embedding,modelo_embedding)
            VALUES (%s,'rag','1',%s,ARRAY[0.1,0.2,0.3]::double precision[],'embeddinggemma')''',(doc,Jsonb(datos)))
        con.execute('INSERT INTO pims_riesgos.versiones_documentales(clave,sha256,original,metadatos,fragmentos) VALUES (%s,%s,%s,%s,%s)',
                    ('archivado.md',huella,original,Jsonb({'version':'anterior'}),Jsonb([{**datos,'embedding':[0.1,0.2,0.3]}])))
    # Persistencia mediante el código existente, con rol histórico y permisos reales.
    os.environ['PIMS_ENTORNO']='local'
    os.environ['PIMS_DATABASE_URL']='host=pims-postgres dbname=pims_riesgos_experimental user=pims_experimental_app'
    from demo import crear_resultado_demo
    from experimento import guardar_evaluacion
    guardar_evaluacion(crear_resultado_demo(),procedencia='demostracion')
    with abrir('pims_riesgos_experimental') as con:
        plan=con.execute('SELECT id FROM gestitel_experimental.tratamientos LIMIT 1').fetchone()[0]
        con.execute('INSERT INTO gestitel_experimental.cambios(tratamiento_id,antes,despues) VALUES (%s,%s,%s)',(plan,Jsonb({'estado':'propuesto'}),Jsonb({'estado':'en_revision'})))
        antes=inventariar(con)
    Path('/tmp/antes.json').write_text(json.dumps(antes,sort_keys=True))
    print('Semilla sintética: siete entidades, originales, versión, vector, evaluación y bitácora.')


def comprobar():
    os.environ['PIMS_ENTORNO']='vps'
    with abrir('pims_rehearsal') as con:
        antes=inventariar(con)
        despues=convertir(con)
        assert antes==despues
        permisos(con)
    # Conflicto seguro: segunda conversión se rechaza sin modificar nada.
    try:
        with abrir('pims_rehearsal') as con:
            convertir(con)
    except ValueError:
        pass
    else:
        raise AssertionError('No detuvo el conflicto de esquema.')
    with abrir('pims_rehearsal') as con:
        assert inventariar(con,True)==despues
    print('Conversión PG17 íntegra; conflicto rechazado; hashes y secuencias coinciden.')


def validar_destino():
    os.environ['PIMS_ENTORNO']='vps'
    os.environ['PIMS_DATABASE_URL']='host=pims-postgres port=5432 dbname=pims user=pims_riesgos_app'
    os.environ['PIMS_SERVICE_TOKEN']='token-sintetico-exclusivo-del-ensayo-000000000'
    with abrir('pims','pims_riesgos_mantenimiento') as con:
        permisos(con)
    with abrir('pims_rehearsal') as ensayo, abrir('pims') as destino, abrir('pims_riesgos_experimental') as origen:
        assert inventariar(ensayo,True)==inventariar(destino,True)==inventariar(origen)
    from db.repositorio import inventario, leer_vectores
    assert len(inventario())==1
    assert len(leer_vectores('embeddinggemma'))==1
    import experimento
    listado=experimento.listar_evaluaciones()
    assert len(listado)==1
    detalle=experimento.obtener_evaluacion(listado[0]['id'])
    assert detalle['planes'] and detalle['reporte_base']
    for tabla,operacion in (('documentos','UPDATE'),('evaluaciones','UPDATE'),('cambios','DELETE')):
        with abrir('pims','pims_riesgos_app') as con:
            assert not con.execute('SELECT has_table_privilege(current_user,%s,%s)',('riesgos.'+tabla,operacion)).fetchone()[0]
    with abrir('pims','pims_riesgos_app') as con:
        assert not con.execute("SELECT has_schema_privilege(current_user,'riesgos','CREATE')").fetchone()[0]
        assert not con.execute("SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()[0]
    # Insertar/editar con las mismas funciones de V3 comprueba secuencias y FK.
    from demo import crear_resultado_demo
    nuevo=experimento.guardar_evaluacion(crear_resultado_demo(),procedencia='demostracion')
    plan=experimento.obtener_evaluacion(nuevo)['planes'][0]
    plan['responsable']='Responsable ficticio'; plan['estado']='en_revision'
    actualizado=experimento.actualizar_plan(plan['id'],plan)
    assert actualizado['version']==plan['version']+1
    assert experimento.listar_cambios_plan(plan['id'])
    from app import app
    cliente=app.test_client()
    cabeceras={'Authorization':'Bearer '+os.environ['PIMS_SERVICE_TOKEN']}
    assert cliente.get('/api/experimento/evaluaciones').status_code==401
    for formato in ('txt','base','csv','html'):
        assert cliente.get('/api/experimento/evaluaciones/'+nuevo+'/reporte?formato='+formato,headers=cabeceras).status_code==200
    for ruta in ('/','/api/documentos','/api/experimento/evaluaciones'):
        assert cliente.get(ruta,headers=cabeceras).status_code==200
    with abrir('pims') as con:
        total=con.execute("SELECT count(*) FROM pg_tables WHERE schemaname='riesgos' AND rowsecurity").fetchone()[0]
        assert total==7
    print('Restauración pims: lectura RAG/vector, permisos, RLS, UUID, escritura, edición y 4 reportes verificados.')


def ddl():
    os.environ['PIMS_ENTORNO']='vps'
    with abrir('pims_vacio','pims_riesgos_mantenimiento') as con:
        inicializar(con); inicializar(con)
        assert con.execute('SELECT count(*) FROM riesgos._migraciones').fetchone()[0]==3
        try:
            with con.transaction():
                con.execute('ALTER TABLE riesgos.evaluaciones ADD COLUMN deriva_sintetica text')
                inicializar(con)
        except ValueError:
            pass
        else:
            raise AssertionError('Debe rechazar estructura alterada fuera de migración.')
        inicializar(con)
    print('Inicialización idempotente (v1+v2+v3) ejecutada dos veces; deriva estructural rechazada y revertida.')


if __name__=='__main__':
    {'sembrar':sembrar,'comprobar':comprobar,'validar':validar_destino,'ddl':ddl}[sys.argv[1]]()
