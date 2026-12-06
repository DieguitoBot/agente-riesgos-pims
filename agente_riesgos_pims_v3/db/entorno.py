"""Destinos cerrados por entorno y composición de SQL de código confiable."""
import os
import re
from pathlib import Path

from psycopg import sql
from psycopg.conninfo import conninfo_to_dict


def modo():
    valor = os.getenv('PIMS_ENTORNO', 'local')
    if valor not in ('local', 'vps'):
        raise ValueError('PIMS_ENTORNO debe ser local o vps.')
    return valor


def secreto(nombre):
    ruta = os.getenv(nombre + '_FILE')
    return Path(ruta).read_text(encoding='utf-8').strip() if ruta else os.getenv(nombre, '')


def base():
    return 'pims' if modo() == 'vps' else 'pims_riesgos_experimental'


def esquema_documental():
    return 'riesgos' if modo() == 'vps' else 'pims_riesgos'


def rol_app():
    return 'pims_riesgos_app' if modo() == 'vps' else 'pims_experimental_app'


def validar_dsn(url, mantenimiento=False):
    if modo() != 'vps':
        return
    parametros = conninfo_to_dict(url)
    esperado = 'pims_riesgos_mantenimiento' if mantenimiento else rol_app()
    if (parametros.get('dbname') != 'pims' or parametros.get('host') != 'pims-postgres'
            or parametros.get('port', '5432') != '5432' or parametros.get('user') != esperado
            or any(k in parametros for k in ('hostaddr', 'service', 'options', 'passfile'))):
        raise ValueError('Destino o identidad PostgreSQL no autorizados para VPS.')


def sql_entorno(texto):
    """Solo recibe SQL estático del código; nunca contenido de una petición.

    No remapea valores ni SQL de dumps. Los únicos identificadores sustituibles
    son dos prefijos históricos constantes, y el destino es constante también.
    """
    if modo() == 'local':
        return texto
    partes = re.split(r'\b(?:pims_riesgos|gestitel_experimental)\b', texto)
    return sql.Composed([elemento for i, parte in enumerate(partes)
                         for elemento in ((sql.Identifier('riesgos'), sql.SQL(parte))
                                          if i else (sql.SQL(parte),))])


def exigir_local():
    if modo() != 'local':
        raise ValueError('Esta herramienta histórica solo admite el modo local.')
