"""DDL idempotente, migraciones incrementales y permisos mínimos. Solo mantenimiento."""
import hashlib
import json
from pathlib import Path

from psycopg import sql
from db.admin import conectar_admin
from db.entorno import modo, rol_app, sql_entorno
from db.traslado import TABLAS

TABLAS_ASINCRONAS = ('trabajos_evaluacion', 'trabajos_evaluacion_eventos')
TABLAS_ASINCRONAS_V3 = ('trabajos_evaluacion', 'trabajos_evaluacion_eventos', 'trabajos_idempotencia')


def huella_estructura(con, tablas=None, esquema='riesgos'):
    objetivo = list(TABLAS if tablas is None else tablas)
    con.execute('SET LOCAL search_path=pg_catalog')
    columnas = con.execute('''SELECT c.relname,a.attname,format_type(a.atttypid,a.atttypmod),
        a.attnotnull,a.attidentity,pg_get_expr(d.adbin,d.adrelid),c.relrowsecurity
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
        LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
        WHERE n.nspname=%s AND c.relname=ANY(%s) ORDER BY c.relname,a.attnum''', (esquema, objetivo)).fetchall()
    restricciones = con.execute('''SELECT t.relname,c.conname,pg_get_constraintdef(c.oid)
        FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace
        WHERE n.nspname=%s AND t.relname=ANY(%s) ORDER BY t.relname,c.conname''', (esquema, objetivo)).fetchall()
    indices = con.execute(
        'SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname=%s AND tablename=ANY(%s) ORDER BY tablename,indexname',
        (esquema, objetivo),
    ).fetchall()
    return hashlib.sha256(json.dumps([columnas, restricciones, indices], sort_keys=True).encode()).hexdigest()


def _aplicar_politica(con, esquema, tabla, rol, operacion, nombre, clausula):
    identificador = sql.Identifier(esquema, tabla)
    existe = con.execute(
        'SELECT 1 FROM pg_policies WHERE schemaname=%s AND tablename=%s AND policyname=%s',
        (esquema, tabla, nombre),
    ).fetchone()
    if not existe:
        con.execute(
            sql.SQL('CREATE POLICY {} ON {} FOR ' + operacion + ' TO {} ' + clausula).format(
                sql.Identifier(nombre), identificador, sql.Identifier(rol)
            )
        )


def _conceder_secuencia_id(con, esquema, tabla, rol):
    secuencia = con.execute('SELECT pg_get_serial_sequence(%s, %s)', (esquema + '.' + tabla, 'id')).fetchone()[0]
    if secuencia:
        nombre = con.execute('SELECT relname FROM pg_class WHERE oid=%s::regclass', (secuencia,)).fetchone()[0]
        con.execute(
            sql.SQL('GRANT USAGE, SELECT ON SEQUENCE {} TO {}').format(
                sql.Identifier(esquema, nombre), sql.Identifier(rol)
            )
        )


def permisos(con):
    excesos = con.execute('''SELECT 1 FROM pg_roles WHERE rolname='pims_riesgos_app'
        AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
        UNION ALL SELECT 1 FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname='pims_riesgos_app')
        UNION ALL SELECT 1 FROM pg_namespace WHERE nspname='riesgos'
        AND nspowner=(SELECT oid FROM pg_roles WHERE rolname='pims_riesgos_app')''').fetchone()
    if excesos:
        raise ValueError('El rol web tiene privilegios, membresías o propiedad no autorizados.')
    tablas = {r[0] for r in con.execute("SELECT tablename FROM pg_tables WHERE schemaname='riesgos'")}
    if not set(TABLAS) <= tablas:
        raise ValueError('Faltan tablas nativas; no se conceden permisos.')
    con.execute('REVOKE ALL ON SCHEMA riesgos FROM PUBLIC')
    con.execute('GRANT USAGE ON SCHEMA riesgos TO pims_riesgos_app')
    for tabla in TABLAS:
        identificador = sql.Identifier('riesgos', tabla)
        con.execute(sql.SQL('REVOKE ALL ON {} FROM PUBLIC, pims_riesgos_app').format(identificador))
        acciones = ('SELECT' if tabla in ('documentos', 'fragmentos', 'versiones_documentales') else
                    'SELECT, INSERT' if tabla in ('evaluaciones', 'cambios') else
                    'SELECT, INSERT, UPDATE' if tabla == 'tratamientos' else
                    'SELECT, INSERT, UPDATE, DELETE')
        con.execute(sql.SQL('GRANT ' + acciones + ' ON {} TO pims_riesgos_app').format(identificador))
        con.execute(sql.SQL('ALTER TABLE {} ENABLE ROW LEVEL SECURITY').format(identificador))
        for operacion in acciones.split(', '):
            nombre = 'vps_' + operacion.lower()
            condicion = 'WITH CHECK (true)' if operacion == 'INSERT' else 'USING (true)'
            if operacion == 'UPDATE':
                condicion += ' WITH CHECK (true)'
            _aplicar_politica(con, 'riesgos', tabla, 'pims_riesgos_app', operacion, nombre, condicion)
        if tabla in ('tratamientos', 'actividades', 'cambios'):
            _conceder_secuencia_id(con, 'riesgos', tabla, 'pims_riesgos_app')
    asincronas_presentes = [t for t in TABLAS_ASINCRONAS if t in tablas]
    if asincronas_presentes and len(asincronas_presentes) != len(TABLAS_ASINCRONAS):
        raise ValueError('Migración asíncrona incompleta en riesgos; revisar antes de conceder permisos.')
    if len(asincronas_presentes) == len(TABLAS_ASINCRONAS):
        for tabla in TABLAS_ASINCRONAS:
            identificador = sql.Identifier('riesgos', tabla)
            con.execute(sql.SQL('REVOKE ALL ON {} FROM PUBLIC, pims_riesgos_app').format(identificador))
            if tabla == 'trabajos_evaluacion':
                con.execute(sql.SQL('GRANT SELECT, INSERT, UPDATE, DELETE ON {} TO pims_riesgos_app').format(identificador))
                con.execute(sql.SQL('ALTER TABLE {} ENABLE ROW LEVEL SECURITY').format(identificador))
                _aplicar_politica(con, 'riesgos', tabla, 'pims_riesgos_app', 'SELECT', 'vps_select', 'USING (true)')
                _aplicar_politica(con, 'riesgos', tabla, 'pims_riesgos_app', 'INSERT', 'vps_insert', 'WITH CHECK (true)')
                _aplicar_politica(con, 'riesgos', tabla, 'pims_riesgos_app', 'UPDATE', 'vps_update', 'USING (true) WITH CHECK (true)')
                _aplicar_politica(
                    con, 'riesgos', tabla, 'pims_riesgos_app', 'DELETE', 'vps_delete_terminal',
                    "USING (estado IN ('completado','fallido','interrumpido','cancelado'))",
                )
            else:
                con.execute(sql.SQL('GRANT SELECT, INSERT ON {} TO pims_riesgos_app').format(identificador))
                con.execute(sql.SQL('ALTER TABLE {} ENABLE ROW LEVEL SECURITY').format(identificador))
                _aplicar_politica(con, 'riesgos', tabla, 'pims_riesgos_app', 'SELECT', 'vps_select', 'USING (true)')
                _aplicar_politica(con, 'riesgos', tabla, 'pims_riesgos_app', 'INSERT', 'vps_insert', 'WITH CHECK (true)')
                _conceder_secuencia_id(con, 'riesgos', tabla, 'pims_riesgos_app')
    if 'trabajos_idempotencia' in tablas:
        identificador = sql.Identifier('riesgos', 'trabajos_idempotencia')
        con.execute(sql.SQL('REVOKE ALL ON {} FROM PUBLIC, pims_riesgos_app').format(identificador))
        con.execute(sql.SQL('GRANT SELECT, INSERT, UPDATE, DELETE ON {} TO pims_riesgos_app').format(identificador))
        con.execute(sql.SQL('ALTER TABLE {} ENABLE ROW LEVEL SECURITY').format(identificador))
        _aplicar_politica(con, 'riesgos', 'trabajos_idempotencia', 'pims_riesgos_app', 'SELECT', 'vps_select', 'USING (true)')
        _aplicar_politica(con, 'riesgos', 'trabajos_idempotencia', 'pims_riesgos_app', 'INSERT', 'vps_insert', 'WITH CHECK (true)')
        _aplicar_politica(con, 'riesgos', 'trabajos_idempotencia', 'pims_riesgos_app', 'UPDATE', 'vps_update', 'USING (true) WITH CHECK (true)')
        # RLS impide eliminar claves de idempotencia antes de que venza su ventana explícita.
        _aplicar_politica(
            con, 'riesgos', 'trabajos_idempotencia', 'pims_riesgos_app', 'DELETE', 'vps_delete_expirada',
            'USING (expira_en < now())',
        )
    con.execute('REVOKE CREATE ON SCHEMA riesgos FROM pims_riesgos_app')


def _migrar_asincrono_v3(con):
    ruta = Path(__file__).parent
    ddl_v3 = (ruta / 'trabajos_v3.sql').read_text(encoding='utf-8')
    huella_v3 = hashlib.sha256(ddl_v3.encode('utf-8')).hexdigest()
    tablas = {r[0] for r in con.execute("SELECT tablename FROM pg_tables WHERE schemaname='riesgos'")}
    fila_v3 = con.execute('SELECT sha256,estructura_sha256 FROM riesgos._migraciones WHERE version=3').fetchone()
    if fila_v3:
        if fila_v3[0] != huella_v3:
            raise ValueError('DDL v3 diferente del registrado: requiere nueva migración revisada.')
        if fila_v3[1] != huella_estructura(con, TABLAS_ASINCRONAS_V3):
            raise ValueError('Estructura asíncrona v3 diferente de la registrada: detener y revisar deriva del esquema.')
        permisos(con)
        return
    if 'trabajos_idempotencia' in tablas:
        raise ValueError('Existe trabajos_idempotencia sin registro v3 en _migraciones: no se adopta automáticamente.')
    con.execute(sql_entorno(ddl_v3))
    permisos(con)
    con.execute('INSERT INTO riesgos._migraciones VALUES (3,%s,%s)', (huella_v3, huella_estructura(con, TABLAS_ASINCRONAS_V3)))


def migrar_asincrono(con):
    """Migraciones incrementales e idempotentes v2 y v3 dentro del esquema riesgos."""
    ruta = Path(__file__).parent
    ddl_trabajos = (ruta / 'trabajos.sql').read_text(encoding='utf-8')
    huella = hashlib.sha256(ddl_trabajos.encode('utf-8')).hexdigest()
    con.execute('SELECT pg_advisory_xact_lock(170018180)')
    tablas = {r[0] for r in con.execute("SELECT tablename FROM pg_tables WHERE schemaname='riesgos'")}
    if not set(TABLAS) <= tablas:
        raise ValueError('Faltan tablas nativas en riesgos; ejecuta primero inicialización o restauración.')
    con.execute('CREATE TABLE IF NOT EXISTS riesgos._migraciones(version integer PRIMARY KEY, sha256 text NOT NULL, estructura_sha256 text NOT NULL)')
    fila_v2 = con.execute('SELECT sha256,estructura_sha256 FROM riesgos._migraciones WHERE version=2').fetchone()
    fila_v3 = con.execute('SELECT version FROM riesgos._migraciones WHERE version=3').fetchone()
    if fila_v2:
        if fila_v2[0] != huella:
            raise ValueError('DDL asíncrono v2 diferente del registrado: requiere nueva migración revisada.')
        if not fila_v3 and fila_v2[1] != huella_estructura(con, TABLAS_ASINCRONAS):
            raise ValueError('Estructura asíncrona v2 diferente de la registrada: detener y revisar deriva del esquema.')
        _migrar_asincrono_v3(con)
        return
    if any(t in tablas for t in TABLAS_ASINCRONAS):
        raise ValueError('Existen tablas asíncronas sin registro en _migraciones: no se adoptan automáticamente.')
    con.execute(sql_entorno(ddl_trabajos))
    permisos(con)
    con.execute('INSERT INTO riesgos._migraciones VALUES (2,%s,%s)', (huella, huella_estructura(con, TABLAS_ASINCRONAS)))
    _migrar_asincrono_v3(con)


def migrar_asincrono_local(con):
    """Aplica las tablas asíncronas v2+v3 en modo local (gestitel_experimental) de forma idempotente."""
    if modo() != 'local':
        raise ValueError('migrar_asincrono_local solo está disponible en PIMS_ENTORNO=local.')
    ruta = Path(__file__).parent
    ddl_v2 = (ruta / 'trabajos.sql').read_text(encoding='utf-8')
    ddl_v3 = (ruta / 'trabajos_v3.sql').read_text(encoding='utf-8')
    con.execute('SELECT pg_advisory_xact_lock(170018180)')
    tablas = {r[0] for r in con.execute("SELECT tablename FROM pg_tables WHERE schemaname='gestitel_experimental'")}
    if 'evaluaciones' not in tablas:
        raise ValueError('Inicializa primero gestitel_experimental antes de crear tablas asíncronas locales.')
    if not set(TABLAS_ASINCRONAS) <= tablas:
        if any(t in tablas for t in TABLAS_ASINCRONAS):
            raise ValueError('Estado parcial de tablas asíncronas en gestitel_experimental.')
        con.execute(ddl_v2)
    if 'trabajos_idempotencia' not in tablas:
        con.execute(ddl_v3)
    rol = rol_app()
    con.execute(sql.SQL('GRANT USAGE ON SCHEMA gestitel_experimental TO {}').format(sql.Identifier(rol)))
    con.execute(sql.SQL('GRANT SELECT, INSERT, UPDATE, DELETE ON gestitel_experimental.trabajos_evaluacion TO {}').format(sql.Identifier(rol)))
    con.execute(sql.SQL('GRANT SELECT, INSERT ON gestitel_experimental.trabajos_evaluacion_eventos TO {}').format(sql.Identifier(rol)))
    con.execute(sql.SQL('GRANT SELECT, INSERT, UPDATE, DELETE ON gestitel_experimental.trabajos_idempotencia TO {}').format(sql.Identifier(rol)))
    _conceder_secuencia_id(con, 'gestitel_experimental', 'trabajos_evaluacion_eventos', rol)


def inicializar(con):
    ruta = Path(__file__).parent
    documental = (ruta / 'schema.sql').read_text(encoding='utf-8')
    operativo = (ruta / 'experimento.sql').read_text(encoding='utf-8').split('GRANT USAGE')[0]
    operativo = operativo.replace('CREATE SCHEMA gestitel_experimental;', '')
    huella = hashlib.sha256((documental + operativo).encode('utf-8')).hexdigest()
    con.execute('SELECT pg_advisory_xact_lock(170018180)')
    existe = con.execute("SELECT to_regclass('riesgos._migraciones')").fetchone()[0]
    if existe:
        fila = con.execute('SELECT sha256,estructura_sha256 FROM riesgos._migraciones WHERE version=1').fetchone()
        if fila:
            if fila[0] != huella:
                raise ValueError('DDL diferente del registrado: requiere nueva migración revisada.')
            if fila[1] != huella_estructura(con):
                raise ValueError('Estructura diferente de la registrada: detener y revisar deriva del esquema.')
            migrar_asincrono(con)
            return
        raise ValueError('riesgos._migraciones no contiene versión 1; usa --migrar-asincrono para esquemas restaurados.')
    objetos = con.execute("SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='riesgos' LIMIT 1").fetchone()
    if objetos:
        raise ValueError('riesgos contiene objetos: no se inicializa ni se mezcla automáticamente.')
    con.execute(sql_entorno(documental))
    con.execute(sql_entorno(operativo))
    permisos(con)
    con.execute('CREATE TABLE riesgos._migraciones(version integer PRIMARY KEY, sha256 text NOT NULL, estructura_sha256 text NOT NULL)')
    con.execute('INSERT INTO riesgos._migraciones VALUES (1,%s,%s)', (huella, huella_estructura(con)))
    migrar_asincrono(con)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument('--solo-permisos', action='store_true', help='Para restauración verificada; no crea tablas ni altera datos')
    grupo.add_argument('--migrar-asincrono', action='store_true', help='Migraciones incrementales v2+v3 idempotentes sobre esquema riesgos existente')
    grupo.add_argument('--local-asincrono', action='store_true', help='Crea tablas asíncronas en gestitel_experimental (solo PIMS_ENTORNO=local)')
    args = parser.parse_args()
    if args.local_asincrono:
        if modo() != 'local':
            raise SystemExit('--local-asincrono solo admite PIMS_ENTORNO=local.')
        with conectar_admin() as con:
            migrar_asincrono_local(con)
    else:
        if modo() != 'vps':
            raise SystemExit('Selecciona explícitamente PIMS_ENTORNO=vps.')
        with conectar_admin() as con:
            if args.solo_permisos:
                permisos(con)
            elif args.migrar_asincrono:
                migrar_asincrono(con)
            else:
                inicializar(con)
