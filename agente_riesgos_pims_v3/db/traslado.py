"""Exportación coherente de solo lectura, verificación determinista por fila/PK y conversión en ensayo PG17.

Credenciales por archivo privado, nunca DSN en argumentos/salida. No carga .env.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

TABLAS = {
    'documentos': 'pims_riesgos',
    'fragmentos': 'pims_riesgos',
    'versiones_documentales': 'pims_riesgos',
    'evaluaciones': 'gestitel_experimental',
    'tratamientos': 'gestitel_experimental',
    'actividades': 'gestitel_experimental',
    'cambios': 'gestitel_experimental',
}

CLAVES_PRIMARIAS = {
    'documentos': ('id',),
    'fragmentos': ('id',),
    'versiones_documentales': ('clave', 'sha256'),
    'evaluaciones': ('id',),
    'tratamientos': ('id',),
    'actividades': ('id',),
    'cambios': ('id',),
}

COLUMNAS_PK_TEXTO = frozenset({'clave', 'sha256'})
_ISO_TIMESTAMPTZ_RE = re.compile(
    r'^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}(?::?\d{2})?)$'
)


def normalizar_valor_canonico(valor):
    """Normaliza explícitamente timestamps con zona, floats y objetos JSON para hashing determinista."""
    if isinstance(valor, dict):
        return {k: normalizar_valor_canonico(valor[k]) for k in sorted(valor)}
    if isinstance(valor, list):
        return [normalizar_valor_canonico(v) for v in valor]
    if isinstance(valor, bool) or valor is None or isinstance(valor, int):
        return valor
    if isinstance(valor, float):
        if not math.isfinite(valor):
            raise ValueError('Valor flotante no finito en verificación histórica.')
        return 0.0 if valor == 0.0 else valor
    if isinstance(valor, str) and _ISO_TIMESTAMPTZ_RE.match(valor):
        iso = valor[:-1] + '+00:00' if valor.endswith('Z') else valor
        if re.search(r'[+-]\d{2}$', iso):
            iso = iso + ':00'
        else:
            iso = re.sub(r'([+-]\d{2})(\d{2})$', r'\1:\2', iso)
        iso = re.sub(
            r'\.(\d{1,5})(?=[+-]\d{2}:\d{2}$)',
            lambda m: '.' + m.group(1).ljust(6, '0'),
            iso,
        )
        try:
            dt = datetime.fromisoformat(iso)
            if dt.tzinfo is not None:
                return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f+00:00')
        except ValueError:
            pass
    return valor


def serializar_fila_canonica(fila_dict):
    """Serializa una fila completa en JSON canónico enlazando PK y todas sus columnas."""
    normalizada = normalizar_valor_canonico(fila_dict)
    return json.dumps(normalizada, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def hash_fila_canonica(fila_dict):
    """Calcula el SHA-256 determinista de la asociación completa de columnas de una fila."""
    return hashlib.sha256(serializar_fila_canonica(fila_dict).encode('utf-8')).hexdigest()


def clave_primaria_canonica(tabla, fila_dict):
    """Construye la clave primaria canónica estable de una fila."""
    cols = CLAVES_PRIMARIAS[tabla]
    if len(cols) == 1:
        return str(fila_dict[cols[0]])
    return json.dumps([str(fila_dict[c]) for c in cols], ensure_ascii=False, separators=(',', ':'))


def _clausula_order_by_pk(tabla):
    partes = []
    for col in CLAVES_PRIMARIAS[tabla]:
        ident = sql.Identifier('t', col)
        if col in COLUMNAS_PK_TEXTO:
            partes.append(sql.SQL('{} COLLATE "C"').format(ident))
        else:
            partes.append(ident)
    return sql.SQL(', ').join(partes)


def inventariar(con, unificado=False, *, incluir_filas=False, incluir_metadatos_pg=False):
    """Inventario determinista independiente de collation, zona horaria y formato de sesión."""
    con.execute("SET LOCAL search_path=pg_catalog")
    con.execute("SET LOCAL TimeZone='UTC'")
    con.execute("SET LOCAL bytea_output='hex'")
    con.execute("SET LOCAL extra_float_digits=1")

    resultado = {
        'version_inventario': 2,
        'normalizacion': {
            'timezone': 'UTC',
            'bytea_output': 'hex',
            'extra_float_digits': 1,
            'orden': 'clave_primaria_con_collate_C_en_texto',
            'serializacion': 'json_canonico_sort_keys_utc',
        },
        'tablas': {},
        'secuencias': {},
        'restricciones': {},
        'indices': {},
    }
    if incluir_metadatos_pg:
        meta_pg = {}
        for param in ('server_version', 'TimeZone', 'bytea_output', 'extra_float_digits'):
            meta_pg[param] = con.execute(sql.SQL('SHOW {}').format(sql.Identifier(param))).fetchone()[0]
        fila_locale = con.execute(
            'SELECT datcollate, datctype FROM pg_catalog.pg_database WHERE datname = current_database()'
        ).fetchone()
        meta_pg['lc_collate'] = fila_locale[0] if fila_locale else None
        meta_pg['lc_ctype'] = fila_locale[1] if fila_locale else None
        resultado['metadatos_pg'] = meta_pg
    if incluir_filas:
        resultado['filas_por_pk'] = {}

    for tabla, anterior in TABLAS.items():
        esquema = 'riesgos' if unificado else anterior
        huella_canonica = hashlib.sha256()
        huella_jsonb_c = hashlib.sha256()
        cantidad = 0
        mapa_filas = {} if incluir_filas else None
        order_pk = _clausula_order_by_pk(tabla)
        consulta = sql.SQL('SELECT to_jsonb(t), to_jsonb(t)::text FROM {}.{} t ORDER BY {}').format(
            sql.Identifier(esquema), sql.Identifier(tabla), order_pk
        )
        for fila_obj, fila_texto in con.execute(consulta):
            if isinstance(fila_obj, str):
                fila_obj = json.loads(fila_obj)
            pk = clave_primaria_canonica(tabla, fila_obj)
            h_fila = hash_fila_canonica(fila_obj)
            huella_canonica.update(f'{pk}:{h_fila}\n'.encode('utf-8'))
            huella_jsonb_c.update(fila_texto.encode('utf-8') + b'\n')
            if mapa_filas is not None:
                if pk in mapa_filas:
                    raise ValueError(f'Clave primaria duplicada detectada en {tabla}: {pk}')
                mapa_filas[pk] = h_fila
            cantidad += 1

        resultado['tablas'][tabla] = {
            'filas': cantidad,
            'clave_primaria': list(CLAVES_PRIMARIAS[tabla]),
            'sha256_filas': huella_canonica.hexdigest(),
            'sha256_jsonb_pk_utc': huella_jsonb_c.hexdigest(),
        }
        if mapa_filas is not None:
            resultado['filas_por_pk'][tabla] = mapa_filas

        relacion = esquema + '.' + tabla
        normalizar = lambda definicion: definicion.replace('pims_riesgos.', 'riesgos.').replace('gestitel_experimental.', 'riesgos.')
        resultado['restricciones'][tabla] = [
            (nombre, normalizar(definicion))
            for nombre, definicion in con.execute(
                'SELECT conname,pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid=%s::regclass ORDER BY conname COLLATE "C"',
                (relacion,),
            )
        ]
        resultado['indices'][tabla] = [
            (nombre, normalizar(definicion))
            for nombre, definicion in con.execute(
                'SELECT indexname,indexdef FROM pg_indexes WHERE schemaname=%s AND tablename=%s ORDER BY indexname COLLATE "C"',
                (esquema, tabla),
            )
        ]
        columnas = con.execute('''SELECT a.attname,s.relname FROM pg_depend d
            JOIN pg_class s ON s.oid=d.objid AND s.relkind='S'
            JOIN pg_attribute a ON a.attrelid=d.refobjid AND a.attnum=d.refobjsubid
            WHERE d.classid='pg_class'::regclass AND d.refclassid='pg_class'::regclass
              AND d.deptype IN ('i','a') AND d.refobjid=%s::regclass ORDER BY a.attname COLLATE "C"''',
            (relacion,)).fetchall()
        for columna, nombre in columnas:
            estado = con.execute(sql.SQL('SELECT last_value,is_called FROM {}.{}').format(
                sql.Identifier(esquema), sql.Identifier(nombre))).fetchone()
            parametros = con.execute('''SELECT seqtypid::regtype::text,seqstart,seqincrement,
                seqmax,seqmin,seqcache,seqcycle FROM pg_sequence WHERE seqrelid=%s::regclass''',
                (esquema + '.' + nombre,)).fetchone()
            resultado['secuencias'][tabla + '.' + columna] = {'estado': estado, 'parametros': parametros}

    errores = {}
    esquema = 'riesgos' if unificado else 'pims_riesgos'
    for tabla in ('documentos', 'versiones_documentales'):
        errores[tabla + '_sha'] = con.execute(sql.SQL(
            "SELECT count(*) FROM {}.{} WHERE sha256<>encode(sha256(original),'hex')").format(
                sql.Identifier(esquema), sql.Identifier(tabla))).fetchone()[0]
    resultado['errores'] = errores
    if any(errores.values()):
        raise ValueError('Originales documentales con huellas inconsistentes; detener traslado.')
    return resultado


def comparar_inventarios_por_fila(origen, destino):
    """Compara determinísticamente dos inventarios por tabla, clave primaria y asociación completa de fila."""
    reporte = {
        'integro_global': True,
        'integro_por_fila': True,
        'metadatos_origen': origen.get('metadatos_pg', {}),
        'metadatos_destino': destino.get('metadatos_pg', {}),
        'tablas': {},
        'diferencias_estructura': {},
    }
    for tabla in TABLAS:
        t_orig = origen.get('tablas', {}).get(tabla, {})
        t_dest = destino.get('tablas', {}).get(tabla, {})
        conteo_igual = t_orig.get('filas') == t_dest.get('filas')
        hash_igual = t_orig.get('sha256_filas') == t_dest.get('sha256_filas')

        detalle = {
            'filas_origen': t_orig.get('filas'),
            'filas_destino': t_dest.get('filas'),
            'conteo_igual': conteo_igual,
            'sha256_filas_igual': hash_igual,
            'verificacion_por_pk_disponible': False,
            'solo_en_origen': [],
            'solo_en_destino': [],
            'filas_con_asociacion_distinta': [],
        }

        f_orig = (origen.get('filas_por_pk') or {}).get(tabla)
        f_dest = (destino.get('filas_por_pk') or {}).get(tabla)
        if isinstance(f_orig, dict) and isinstance(f_dest, dict):
            detalle['verificacion_por_pk_disponible'] = True
            pks_orig = set(f_orig)
            pks_dest = set(f_dest)
            solo_orig = sorted(pks_orig - pks_dest)
            solo_dest = sorted(pks_dest - pks_orig)
            distintas = sorted(pk for pk in (pks_orig & pks_dest) if f_orig[pk] != f_dest[pk])
            detalle['solo_en_origen'] = solo_orig
            detalle['solo_en_destino'] = solo_dest
            detalle['filas_con_asociacion_distinta'] = distintas
            detalle['coincidencias_exactas_pk'] = len(pks_orig & pks_dest) - len(distintas)
            if solo_orig or solo_dest or distintas:
                reporte['integro_por_fila'] = False
                reporte['integro_global'] = False

        if not conteo_igual or not hash_igual:
            reporte['integro_global'] = False
            if not detalle['verificacion_por_pk_disponible']:
                reporte['integro_por_fila'] = False

        reporte['tablas'][tabla] = detalle

    for seccion in ('restricciones', 'indices', 'secuencias'):
        if origen.get(seccion) != destino.get(seccion):
            reporte['diferencias_estructura'][seccion] = True
            reporte['integro_global'] = False
    return reporte


def conexion_archivo(ruta, *, permitir_remoto_lectura=False):
    parametros = conninfo_to_dict(Path(ruta).read_text().strip())
    host = parametros.get('host', '')
    es_local = host in ('localhost', '127.0.0.1', '::1') or host.startswith('/')
    if not permitir_remoto_lectura and not es_local:
        raise ValueError('El traslado solo admite origen/ensayo local explícito.')
    if any(k in parametros for k in ('hostaddr', 'service', 'options')):
        raise ValueError('Opciones de conexión no autorizadas.')
    return parametros


def exportar(credencial, directorio):
    parametros = conexion_archivo(credencial)
    if parametros.get('dbname') != 'pims_riesgos_experimental':
        raise ValueError('Solo se exporta la base histórica V3 local.')
    version = subprocess.run(['pg_dump', '--version'], capture_output=True, text=True, check=True).stdout
    mayor = re.search(r'\b(\d+)\.', version)
    if not mayor or int(mayor[1]) != 17:
        raise ValueError('Selecciona explícitamente el cliente pg_dump 17 mediante PATH.')
    ruta = Path(directorio)
    ruta.mkdir(mode=0o700)  # Existente: detener, nunca sobrescribir un respaldo.
    entorno = {k: v for k, v in os.environ.items() if not k.startswith('PG')}
    for campo, variable in (('host', 'PGHOST'), ('port', 'PGPORT'), ('user', 'PGUSER'),
                            ('password', 'PGPASSWORD'), ('dbname', 'PGDATABASE')):
        if campo in parametros:
            entorno[variable] = parametros[campo]
    with psycopg.connect(**parametros) as con:
        con.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        snapshot = con.execute('SELECT pg_export_snapshot()').fetchone()[0]
        manifiesto = inventariar(con, incluir_filas=True)
        subprocess.run(['pg_dump', '-Fc', '--no-owner', '--no-acl', '--strict-names',
                        '--schema=pims_riesgos', '--schema=gestitel_experimental',
                        '--snapshot=' + snapshot, '--file=' + str(ruta / 'historico.dump')],
                       env=entorno, check=True, capture_output=True)
        if inventariar(con, incluir_filas=True) != manifiesto:
            raise ValueError('Las secuencias cambiaron durante el respaldo; detener escrituras y repetir en otra carpeta.')
        (ruta / 'manifiesto.json').write_text(json.dumps(manifiesto, sort_keys=True, indent=2))
    os.chmod(ruta / 'historico.dump', 0o600)
    os.chmod(ruta / 'manifiesto.json', 0o600)


def convertir(con):
    if con.info.dbname != 'pims_rehearsal' or con.info.server_version // 10000 != 17:
        raise ValueError('Conversión exclusiva de pims_rehearsal en PostgreSQL 17.')
    con.execute("SELECT pg_advisory_xact_lock(170018180)")
    if con.execute("SELECT 1 FROM pg_namespace WHERE nspname='riesgos'").fetchone():
        raise ValueError('El esquema riesgos ya existe; no se mezcla ni sobrescribe.')
    objetos = con.execute('''SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname IN ('pims_riesgos','gestitel_experimental') AND c.relkind IN ('r','p','v','m','f')''').fetchall()
    if set(objetos) != {(e, t) for t, e in TABLAS.items()}:
        raise ValueError('Inventario histórico inesperado: revisar antes de convertir.')
    extras = con.execute('''SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname IN ('pims_riesgos','gestitel_experimental')
        UNION ALL SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace
        WHERE n.nspname IN ('pims_riesgos','gestitel_experimental') AND t.typtype IN ('e','d','r','m')''').fetchone()
    if extras:
        raise ValueError('Rutinas o tipos adicionales: requieren migración específica revisada.')
    sueltas = con.execute('''SELECT 1 FROM pg_class s JOIN pg_namespace n ON n.oid=s.relnamespace
        WHERE n.nspname IN ('pims_riesgos','gestitel_experimental') AND s.relkind='S'
        AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_class'::regclass
            AND d.objid=s.oid AND d.refclassid='pg_class'::regclass AND d.deptype IN ('a','i'))''').fetchone()
    if sueltas:
        raise ValueError('Secuencias independientes: requieren un plan explícito, no se omiten.')
    antes_filas = inventariar(con, incluir_filas=True)
    con.execute('ALTER SCHEMA pims_riesgos RENAME TO riesgos')
    for tabla, esquema in TABLAS.items():
        if esquema == 'gestitel_experimental':
            con.execute(sql.SQL('ALTER TABLE {}.{} SET SCHEMA riesgos').format(sql.Identifier(esquema), sql.Identifier(tabla)))
    # SET SCHEMA mueve índices, restricciones y secuencias OWNED BY / IDENTITY.
    politicas = con.execute("SELECT tablename,policyname FROM pg_policies WHERE schemaname='riesgos'").fetchall()
    for tabla, politica in politicas:
        con.execute(sql.SQL('ALTER POLICY {} ON riesgos.{} TO pims_riesgos_app').format(
            sql.Identifier(politica), sql.Identifier(tabla)))
    despues_filas = inventariar(con, unificado=True, incluir_filas=True)
    comparacion = comparar_inventarios_por_fila(antes_filas, despues_filas)
    if not comparacion['integro_global']:
        raise ValueError('Cambió el inventario al mover esquemas; transacción revertida.')
    despues = {k: v for k, v in despues_filas.items() if k != 'filas_por_pk'}
    return despues


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operacion', choices=('exportar', 'convertir', 'inventario', 'comparar'))
    parser.add_argument('--credencial', type=Path)
    parser.add_argument('--directorio', type=Path)
    parser.add_argument('--manifiesto', type=Path, help='Manifiesto del snapshot exportado, obligatorio para convertir')
    parser.add_argument('--unificado', action='store_true', help='Leer el esquema unificado riesgos en operación inventario')
    parser.add_argument('--incluir-filas', action='store_true', help='Incluir mapa SHA-256 por clave primaria de cada fila')
    parser.add_argument('--solo-lectura-remota', action='store_true', help='Autorizar lectura de inventario contra host distinto de localhost (p. ej. contenedor pims-postgres)')
    parser.add_argument('--salida', type=Path, help='Archivo JSON donde escribir el inventario o comparación')
    parser.add_argument('--origen', type=Path, help='Archivo JSON de inventario origen para comparar')
    parser.add_argument('--destino', type=Path, help='Archivo JSON de inventario destino para comparar')
    args = parser.parse_args()

    if args.operacion == 'comparar':
        if not args.origen or not args.destino:
            parser.error('comparar requiere --origen y --destino')
        res = comparar_inventarios_por_fila(
            json.loads(args.origen.read_text(encoding='utf-8')),
            json.loads(args.destino.read_text(encoding='utf-8')),
        )
        texto = json.dumps(res, sort_keys=True, ensure_ascii=False, indent=2)
        if args.salida:
            args.salida.write_text(texto, encoding='utf-8')
        print(texto)
        if not res['integro_por_fila']:
            raise SystemExit(2)
        return

    if not args.credencial:
        parser.error(f'{args.operacion} requiere --credencial')

    if args.operacion == 'exportar':
        if not args.directorio:
            parser.error('exportar requiere --directorio nuevo')
        exportar(args.credencial, args.directorio)
        return

    if args.operacion == 'convertir':
        parametros = conexion_archivo(args.credencial)
        if parametros.get('dbname') != 'pims_rehearsal':
            raise ValueError('Solo se admite una base de ensayo local.')
        if not args.manifiesto:
            parser.error('convertir requiere --manifiesto del origen exportado')
        esperado = json.loads(args.manifiesto.read_text(encoding='utf-8'))
        with psycopg.connect(**parametros) as con:
            actual = inventariar(con, incluir_filas=bool(esperado.get('filas_por_pk')))
            comp = comparar_inventarios_por_fila(esperado, actual)
            if not comp['integro_global']:
                raise ValueError('La restauración no coincide con el manifiesto exportado.')
            resultado = convertir(con)
        print(json.dumps(resultado, sort_keys=True, ensure_ascii=False))
        return

    # Operación inventario (estrictamente solo lectura; nunca modifica datos históricos).
    parametros = conexion_archivo(args.credencial, permitir_remoto_lectura=args.solo_lectura_remota)
    with psycopg.connect(**parametros) as con:
        con.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        resultado = inventariar(con, unificado=args.unificado, incluir_filas=args.incluir_filas, incluir_metadatos_pg=True)
    texto = json.dumps(resultado, sort_keys=True, ensure_ascii=False, indent=2)
    if args.salida:
        args.salida.write_text(texto, encoding='utf-8')
    print(texto)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, psycopg.Error, subprocess.CalledProcessError):
        raise SystemExit('Traslado detenido. Revisar configuración/inventario en un canal privado; no se imprimen credenciales.') from None
