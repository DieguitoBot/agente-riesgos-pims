"""Exportación coherente de solo lectura y conversión EXCLUSIVA en ensayo PG17.

Credenciales por archivo privado, nunca DSN en argumentos/salida. No carga .env.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

TABLAS = {'documentos': 'pims_riesgos', 'fragmentos': 'pims_riesgos',
          'versiones_documentales': 'pims_riesgos', 'evaluaciones': 'gestitel_experimental',
          'tratamientos': 'gestitel_experimental', 'actividades': 'gestitel_experimental',
          'cambios': 'gestitel_experimental'}


def inventariar(con, unificado=False):
    # Representación de pg_get_constraintdef independiente del search_path del rol.
    con.execute("SET LOCAL search_path=pg_catalog")
    resultado = {'tablas': {}, 'secuencias': {}, 'restricciones': {}, 'indices': {}}
    for tabla, anterior in TABLAS.items():
        esquema = 'riesgos' if unificado else anterior
        huella, cantidad = hashlib.sha256(), 0
        for (fila,) in con.execute(sql.SQL('SELECT to_jsonb(t)::text FROM {}.{} t ORDER BY to_jsonb(t)::text').format(
                sql.Identifier(esquema), sql.Identifier(tabla))):
            huella.update(fila.encode() + b'\n')
            cantidad += 1
        resultado['tablas'][tabla] = {'filas': cantidad, 'sha256_filas': huella.hexdigest()}
        relacion=esquema+'.'+tabla
        normalizar=lambda definicion: definicion.replace('pims_riesgos.', 'riesgos.').replace('gestitel_experimental.', 'riesgos.')
        resultado['restricciones'][tabla] = [(nombre,normalizar(definicion)) for nombre,definicion in con.execute(
            'SELECT conname,pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid=%s::regclass ORDER BY conname', (relacion,))]
        resultado['indices'][tabla] = [(nombre,normalizar(definicion)) for nombre,definicion in con.execute(
            'SELECT indexname,indexdef FROM pg_indexes WHERE schemaname=%s AND tablename=%s ORDER BY indexname', (esquema,tabla))]
        columnas = con.execute('''SELECT a.attname,s.relname FROM pg_depend d
            JOIN pg_class s ON s.oid=d.objid AND s.relkind='S'
            JOIN pg_attribute a ON a.attrelid=d.refobjid AND a.attnum=d.refobjsubid
            WHERE d.classid='pg_class'::regclass AND d.refclassid='pg_class'::regclass
              AND d.deptype IN ('i','a') AND d.refobjid=%s::regclass ORDER BY a.attname''',
            (relacion,)).fetchall()
        for columna,nombre in columnas:
            estado=con.execute(sql.SQL('SELECT last_value,is_called FROM {}.{}').format(
                sql.Identifier(esquema), sql.Identifier(nombre))).fetchone()
            parametros=con.execute('''SELECT seqtypid::regtype::text,seqstart,seqincrement,
                seqmax,seqmin,seqcache,seqcycle FROM pg_sequence WHERE seqrelid=%s::regclass''',
                (esquema+'.'+nombre,)).fetchone()
            resultado['secuencias'][tabla+'.'+columna] = {'estado':estado,'parametros':parametros}
    errores = {}
    esquema = 'riesgos' if unificado else 'pims_riesgos'
    for tabla in ('documentos', 'versiones_documentales'):
        errores[tabla+'_sha'] = con.execute(sql.SQL(
            "SELECT count(*) FROM {}.{} WHERE sha256<>encode(sha256(original),'hex')").format(
                sql.Identifier(esquema), sql.Identifier(tabla))).fetchone()[0]
    resultado['errores'] = errores
    if any(errores.values()):
        raise ValueError('Originales documentales con huellas inconsistentes; detener traslado.')
    return resultado


def conexion_archivo(ruta):
    parametros = conninfo_to_dict(Path(ruta).read_text().strip())
    if parametros.get('host') not in ('localhost', '127.0.0.1', '::1') and not parametros.get('host', '').startswith('/'):
        raise ValueError('El traslado solo admite origen/ensayo local explícito.')
    if any(k in parametros for k in ('hostaddr', 'service', 'options')):
        raise ValueError('Opciones de conexión no autorizadas.')
    return parametros


def exportar(credencial, directorio):
    parametros = conexion_archivo(credencial)
    if parametros.get('dbname') != 'pims_riesgos_experimental':
        raise ValueError('Solo se exporta la base histórica V3 local.')
    version=subprocess.run(['pg_dump','--version'],capture_output=True,text=True,check=True).stdout
    import re
    mayor=re.search(r'\b(\d+)\.',version)
    if not mayor or int(mayor[1]) != 17:
        raise ValueError('Selecciona explícitamente el cliente pg_dump 17 mediante PATH.')
    ruta = Path(directorio)
    ruta.mkdir(mode=0o700)  # Existente: detener, nunca sobrescribir un respaldo.
    entorno = {k: v for k, v in os.environ.items() if not k.startswith('PG')}
    for campo, variable in (('host','PGHOST'), ('port','PGPORT'), ('user','PGUSER'),
                            ('password','PGPASSWORD'), ('dbname','PGDATABASE')):
        if campo in parametros:
            entorno[variable] = parametros[campo]
    with psycopg.connect(**parametros) as con:
        con.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        snapshot = con.execute('SELECT pg_export_snapshot()').fetchone()[0]
        manifiesto = inventariar(con)
        subprocess.run(['pg_dump', '-Fc', '--no-owner', '--no-acl', '--strict-names',
                        '--schema=pims_riesgos', '--schema=gestitel_experimental',
                        '--snapshot='+snapshot, '--file='+str(ruta/'historico.dump')],
                       env=entorno, check=True, capture_output=True)
        if inventariar(con) != manifiesto:
            raise ValueError('Las secuencias cambiaron durante el respaldo; detener escrituras y repetir en otra carpeta.')
        (ruta/'manifiesto.json').write_text(json.dumps(manifiesto, sort_keys=True, indent=2))
    os.chmod(ruta/'historico.dump', 0o600)
    os.chmod(ruta/'manifiesto.json', 0o600)


def convertir(con):
    if con.info.dbname != 'pims_rehearsal' or con.info.server_version // 10000 != 17:
        raise ValueError('Conversión exclusiva de pims_rehearsal en PostgreSQL 17.')
    con.execute("SELECT pg_advisory_xact_lock(170018180)")
    if con.execute("SELECT 1 FROM pg_namespace WHERE nspname='riesgos'").fetchone():
        raise ValueError('El esquema riesgos ya existe; no se mezcla ni sobrescribe.')
    objetos = con.execute('''SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname IN ('pims_riesgos','gestitel_experimental') AND c.relkind IN ('r','p','v','m','f')''').fetchall()
    if set(objetos) != {(e,t) for t,e in TABLAS.items()}:
        raise ValueError('Inventario histórico inesperado: revisar antes de convertir.')
    extras=con.execute('''SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname IN ('pims_riesgos','gestitel_experimental')
        UNION ALL SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace
        WHERE n.nspname IN ('pims_riesgos','gestitel_experimental') AND t.typtype IN ('e','d','r','m')''').fetchone()
    if extras:
        raise ValueError('Rutinas o tipos adicionales: requieren migración específica revisada.')
    sueltas=con.execute('''SELECT 1 FROM pg_class s JOIN pg_namespace n ON n.oid=s.relnamespace
        WHERE n.nspname IN ('pims_riesgos','gestitel_experimental') AND s.relkind='S'
        AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass
            AND d.objid=s.oid AND d.refclassid='pg_class'::regclass AND d.deptype IN ('a','i'))''').fetchone()
    if sueltas:
        raise ValueError('Secuencias independientes: requieren un plan explícito, no se omiten.')
    antes = inventariar(con)
    con.execute('ALTER SCHEMA pims_riesgos RENAME TO riesgos')
    for tabla, esquema in TABLAS.items():
        if esquema == 'gestitel_experimental':
            con.execute(sql.SQL('ALTER TABLE {}.{} SET SCHEMA riesgos').format(sql.Identifier(esquema), sql.Identifier(tabla)))
    # SET SCHEMA mueve índices, restricciones y secuencias OWNED BY / IDENTITY.
    politicas = con.execute("SELECT tablename,policyname FROM pg_policies WHERE schemaname='riesgos'").fetchall()
    for tabla, politica in politicas:
        con.execute(sql.SQL('ALTER POLICY {} ON riesgos.{} TO pims_riesgos_app').format(
            sql.Identifier(politica), sql.Identifier(tabla)))
    despues = inventariar(con, unificado=True)
    if antes != despues:
        raise ValueError('Cambió el inventario al mover esquemas; transacción revertida.')
    return despues


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operacion', choices=('exportar', 'convertir', 'inventario'))
    parser.add_argument('--credencial', type=Path, required=True)
    parser.add_argument('--directorio', type=Path)
    parser.add_argument('--manifiesto', type=Path, help='Manifiesto del snapshot exportado, obligatorio para convertir')
    args = parser.parse_args()
    if args.operacion == 'exportar':
        if not args.directorio:
            parser.error('exportar requiere --directorio nuevo')
        exportar(args.credencial, args.directorio)
    else:
        parametros = conexion_archivo(args.credencial)
        if parametros.get('dbname') != 'pims_rehearsal':
            raise ValueError('Solo se admite una base de ensayo local.')
        with psycopg.connect(**parametros) as con:
            if args.operacion == 'convertir':
                if not args.manifiesto:
                    parser.error('convertir requiere --manifiesto del origen exportado')
                esperado=json.loads(args.manifiesto.read_text())
                actual=inventariar(con)
                if json.dumps(actual,sort_keys=True)!=json.dumps(esperado,sort_keys=True):
                    raise ValueError('La restauración no coincide con el manifiesto exportado.')
                resultado = convertir(con)
            else:
                con.execute('SET TRANSACTION READ ONLY')
                resultado = inventariar(con, unificado=True)
            print(json.dumps(resultado, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, psycopg.Error, subprocess.CalledProcessError):
        raise SystemExit('Traslado detenido. Revisar configuración/inventario en un canal privado; no se imprimen credenciales.') from None
