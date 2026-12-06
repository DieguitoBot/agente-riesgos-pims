"""Mantenimiento explícito; nunca usado por las rutas HTTP."""
from contextlib import contextmanager
from pathlib import Path
import os
import shutil
import psycopg
from psycopg import sql
from dotenv import load_dotenv
from db.entorno import base, modo, rol_app, esquema_documental, secreto, validar_dsn

NOMBRE = 'pims_riesgos_experimental'
ROL = 'pims_experimental_app'

def binario(nombre):
    ruta = shutil.which(nombre)
    candidatos = sorted(Path('/usr/lib/postgresql').glob(f'*/bin/{nombre}'), reverse=True)
    if ruta: return ruta
    if candidatos: return str(candidatos[0])
    raise SystemExit('Instala los binarios de PostgreSQL.')

def habilitar_lectura(con):
    esquema, rol = esquema_documental(), rol_app()
    con.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(esquema), sql.Identifier(rol)))
    for tabla in ('documentos', 'fragmentos', 'versiones_documentales'):
        con.execute(sql.SQL('GRANT SELECT ON {}.{} TO {}').format(sql.Identifier(esquema), sql.Identifier(tabla), sql.Identifier(rol)))
        if not con.execute('SELECT 1 FROM pg_policies WHERE schemaname=%s AND tablename=%s AND policyname=%s', (esquema, tabla, 'lectura_v3')).fetchone():
            con.execute(sql.SQL('CREATE POLICY lectura_v3 ON {}.{} FOR SELECT TO {} USING (true)').format(sql.Identifier(esquema), sql.Identifier(tabla), sql.Identifier(rol)))

@contextmanager
def conectar_admin():
    load_dotenv(Path(__file__).resolve().parents[1] / '.env', override=False)
    url = secreto('PIMS_DATABASE_ADMIN_URL')
    if not url: raise ValueError('Configura PIMS_DATABASE_ADMIN_URL únicamente para mantenimiento de V3.')
    validar_dsn(url, mantenimiento=True)
    with psycopg.connect(url, connect_timeout=5) as con:
        if con.info.dbname != base():
            raise ValueError('El mantenimiento solo admite la base de V3.')
        yield con
