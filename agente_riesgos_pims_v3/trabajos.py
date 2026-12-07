"""Cola, exclusión global, idempotencia durable y ciclo de vida en PostgreSQL."""
from contextlib import contextmanager
from datetime import date, datetime
import hashlib
import json
import os
import re
import uuid

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from config import obtener_configuracion, obtener_modelo
from db.entorno import base, modo, secreto, sql_entorno, validar_dsn
from db.repositorio import BaseNoDisponible, conectar
import experimento as gestion
from skills.evaluacion_riesgo import _validar_entradas

ESTADOS_TRABAJO = ('pendiente', 'en_curso', 'completado', 'fallido', 'interrumpido', 'cancelado')
ESTADOS_TERMINALES = ('completado', 'fallido', 'interrumpido', 'cancelado')
PATRON_IDEMPOTENCIA = re.compile(r'^[A-Za-z0-9_.:-]{8,128}$')
CANDADO_ADMISION_COLA = 170018181
CANDADO_WORKER_EXCLUSIVO = 170018182
CANDADO_RECLAMO_TRABAJO = 170018183
CANDADO_EVALUACION_ACTIVA = 170018184


class TrabajoNoEncontrado(LookupError):
    pass


class AccesoDenegadoTrabajo(PermissionError):
    pass


class ConflictoIdempotencia(ValueError):
    pass


class ColaLlena(RuntimeError):
    pass


class RegistroIdempotenciaLleno(ColaLlena):
    pass


def _entero_entorno(nombre, defecto, minimo, maximo):
    raw = os.getenv(nombre, str(defecto)).strip()
    try:
        valor = int(raw)
    except ValueError as exc:
        raise ValueError(f'{nombre} debe ser un entero entre {minimo} y {maximo}.') from exc
    if not minimo <= valor <= maximo:
        raise ValueError(f'{nombre} debe estar entre {minimo} y {maximo}.')
    return valor


def _flotante_entorno(nombre, defecto, minimo, maximo):
    raw = os.getenv(nombre, str(defecto)).strip()
    try:
        valor = float(raw)
    except ValueError as exc:
        raise ValueError(f'{nombre} debe ser un número entre {minimo} y {maximo}.') from exc
    if not minimo <= valor <= maximo:
        raise ValueError(f'{nombre} debe estar entre {minimo} y {maximo}.')
    return valor


def configuracion_asincrona():
    arrendamiento = _entero_entorno('PIMS_ASYNC_ARRENDAMIENTO_SEGUNDOS', 120, 15, 600)
    latido = _entero_entorno('PIMS_ASYNC_LATIDO_SEGUNDOS', 30, 5, 120)
    if latido >= arrendamiento:
        raise ValueError('PIMS_ASYNC_LATIDO_SEGUNDOS debe ser menor que PIMS_ASYNC_ARRENDAMIENTO_SEGUNDOS.')
    return {
        'max_cola': _entero_entorno('PIMS_ASYNC_MAX_COLA', 5, 1, 100),
        'tiempo_maximo_segundos': _entero_entorno('PIMS_ASYNC_TIEMPO_MAXIMO_SEGUNDOS', 1800, 30, 7200),
        'max_espera_cola_segundos': _entero_entorno('PIMS_ASYNC_MAX_ESPERA_COLA_SEGUNDOS', 900, 30, 7200),
        'arrendamiento_segundos': arrendamiento,
        'latido_segundos': latido,
        'max_intentos': _entero_entorno('PIMS_ASYNC_MAX_INTENTOS', 1, 1, 3),
        'max_historial': _entero_entorno('PIMS_ASYNC_MAX_HISTORIAL', 500, 10, 10000),
        'retencion_horas': _entero_entorno('PIMS_ASYNC_RETENCION_HORAS', 168, 1, 8760),
        'idempotencia_horas': _entero_entorno('PIMS_ASYNC_IDEMPOTENCIA_HORAS', 720, 1, 8760),
        'max_idempotencia': _entero_entorno('PIMS_ASYNC_MAX_IDEMPOTENCIA', 10000, 10, 100000),
        'poll_segundos': _flotante_entorno('PIMS_ASYNC_POLL_SEGUNDOS', 1.5, 0.05, 30.0),
    }


@contextmanager
def exclusion_evaluacion_global(*, verificar_trabajo_en_curso=False):
    """Exclusión mutua compartida en PostgreSQL entre POST /api/evaluar (incl. UI) y worker_riesgos.

    Usa un candado consultivo de sesión (pg_try_advisory_lock) en una conexión dedicada:
    se libera automáticamente si el proceso cae abruptamente (SIGKILL).
    """
    url = secreto('PIMS_DATABASE_URL')
    if not url:
        raise BaseNoDisponible('Configura PIMS_DATABASE_URL para exclusión global de evaluaciones.')
    validar_dsn(url)
    con = None
    adquirido = False
    try:
        con = psycopg.connect(
            url, connect_timeout=5, autocommit=True,
            keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=3,
        )
        if con.info.dbname != base():
            raise BaseNoDisponible('La exclusión solo admite la base autorizada del agente.')
        adquirido = bool(
            con.execute('SELECT pg_try_advisory_lock(%s)', (CANDADO_EVALUACION_ACTIVA,)).fetchone()[0]
        )
        if adquirido and verificar_trabajo_en_curso:
            try:
                activo = con.execute(
                    sql_entorno("SELECT 1 FROM gestitel_experimental.trabajos_evaluacion WHERE estado='en_curso' LIMIT 1")
                ).fetchone()
                if activo:
                    con.execute('SELECT pg_advisory_unlock(%s)', (CANDADO_EVALUACION_ACTIVA,))
                    adquirido = False
            except psycopg.errors.UndefinedTable:
                pass
        if not adquirido:
            con.close()
            con = None
        yield adquirido
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo acceder a PostgreSQL para exclusión de evaluaciones.') from exc
    finally:
        if con is not None:
            try:
                if adquirido:
                    con.execute('SELECT pg_advisory_unlock(%s)', (CANDADO_EVALUACION_ACTIVA,))
            except Exception:
                pass
            try:
                con.close()
            except Exception:
                pass


def serializar(valor):
    if isinstance(valor, (date, datetime, uuid.UUID)):
        return valor.isoformat() if hasattr(valor, 'isoformat') else str(valor)
    if isinstance(valor, dict):
        return {k: serializar(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [serializar(v) for v in valor]
    return valor


def _uuid_o_error(valor, mensaje='Trabajo no encontrado.'):
    try:
        return uuid.UUID(str(valor))
    except (ValueError, TypeError) as exc:
        raise TrabajoNoEncontrado(mensaje) from exc


def validar_clave_idempotencia(clave):
    if clave is None:
        return None
    if not isinstance(clave, str) or not PATRON_IDEMPOTENCIA.fullmatch(clave):
        raise ValueError(
            'Idempotency-Key debe tener entre 8 y 128 caracteres alfanuméricos, punto, guion, dos puntos o subrayado.'
        )
    return clave


def hash_clave_idempotencia(actor, clave):
    return hashlib.sha256((actor + '\0' + clave).encode('utf-8')).hexdigest()


def validar_entrada_asincrona(datos):
    if not isinstance(datos, dict):
        raise ValueError('Envía un objeto JSON válido con los datos de evaluación.')
    descripcion, categorias = _validar_entradas(
        datos.get('descripcion'),
        datos.get('probabilidad'),
        datos.get('impacto'),
        datos.get('categorias'),
    )
    rol_privacidad = datos.get('rol_privacidad', 'no_definido')
    if rol_privacidad not in ('responsable', 'encargado', 'ambos', 'no_definido'):
        raise ValueError('Rol de privacidad inválido.')
    modelo = datos.get('modelo')
    if modelo is not None:
        obtener_configuracion(modelo)
        modelo = modelo.strip()
    exigir_ia = datos.get('exigir_ia', True)
    if type(exigir_ia) is not bool:
        raise ValueError('exigir_ia debe ser un booleano.')
    return {
        'descripcion': descripcion,
        'probabilidad': datos['probabilidad'],
        'impacto': datos['impacto'],
        'categorias': categorias,
        'rol_privacidad': rol_privacidad,
        'modelo': modelo,
        'exigir_ia': exigir_ia,
    }


def huella_entrada(entrada_normalizada):
    canonico = dict(entrada_normalizada)
    canonico['modelo_efectivo'] = canonico['modelo'] or obtener_modelo()
    serializado = json.dumps(canonico, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(serializado.encode('utf-8')).hexdigest()


def _validar_trazabilidad(trazabilidad):
    limpia = {}
    for campo in ('request_id', 'correlation_id', 'execution_id'):
        valor = (trazabilidad or {}).get(campo)
        if valor is not None and valor != '':
            try:
                limpia[campo] = str(uuid.UUID(str(valor)))
            except (ValueError, TypeError) as exc:
                raise ValueError(f'Identificador de trazabilidad inválido en {campo}.') from exc
        else:
            limpia[campo] = None
    if not limpia['request_id']:
        limpia['request_id'] = str(uuid.uuid4())
    return limpia


def _cargar_resultado_evaluacion(con, evaluacion_id):
    fila = con.execute(
        sql_entorno('SELECT id, resultado FROM gestitel_experimental.evaluaciones WHERE id=%s'),
        (evaluacion_id,),
    ).fetchone()
    if not fila:
        return None
    resultado = dict(fila[1]) if isinstance(fila[1], dict) else fila[1]
    if isinstance(resultado, dict):
        resultado.setdefault('evaluacion_id', str(fila[0]))
        resultado['experimento_id'] = str(fila[0])
    return resultado


def _sincronizar_idempotencia(con, trabajo_id, estado, evaluacion_id=None):
    con.execute(
        sql_entorno('''UPDATE gestitel_experimental.trabajos_idempotencia
            SET estado_final=%s, evaluacion_id=COALESCE(%s, evaluacion_id)
            WHERE trabajo_id=%s'''),
        (estado, evaluacion_id, trabajo_id),
    )


def _formatear_desde_idempotencia(con, idem):
    trabajo_id = str(idem['trabajo_id'])
    evaluacion_id = str(idem['evaluacion_id']) if idem.get('evaluacion_id') else None
    estado = idem.get('estado_final') or ('completado' if evaluacion_id else 'interrumpido')
    resultado = _cargar_resultado_evaluacion(con, idem['evaluacion_id']) if (estado == 'completado' and evaluacion_id) else None
    traza = {'trabajo_id': trabajo_id}
    if isinstance(resultado, dict) and isinstance(resultado.get('trazabilidad'), dict):
        traza.update(resultado['trazabilidad'])
    if evaluacion_id:
        traza['evaluacion_id'] = evaluacion_id
    return {
        'trabajo_id': trabajo_id,
        'estado': estado,
        'reutilizado': True,
        'historial_purgado': True,
        'evaluacion_id': evaluacion_id,
        'evaluacion_objetivo_id': str(idem['evaluacion_objetivo_id']),
        'trazabilidad': traza,
        'creado_en': serializar(idem.get('creado_en')),
        'actualizado_en': serializar(idem.get('creado_en')),
        'iniciado_en': None,
        'finalizado_en': None,
        'latido_en': None,
        'expira_cola_en': None,
        'duracion_segundos': None,
        'intentos': 1,
        'max_intentos': 1,
        'tiempo_maximo_segundos': None,
        'cancelacion_solicitada': estado == 'cancelado',
        'cancelacion_solicitada_en': None,
        'consulta_url': f'/api/evaluaciones/asincronas/{trabajo_id}',
        'cancelar_url': f'/api/evaluaciones/asincronas/{trabajo_id}/cancelar',
        'reporte_url': f'/api/experimento/evaluaciones/{evaluacion_id}/reporte' if evaluacion_id else None,
        'codigo_error': None,
        'error': None,
        'detalle_estado': (
            'Clave de idempotencia vigente recuperada desde el registro durable tras purga del historial detallado.'
        ),
        'resultado': resultado,
    }


def _formatear_trabajo(con, fila, *, reutilizado=False, incluir_eventos=False, incluir_resultado=True):
    trabajo_id = str(fila['id'])
    evaluacion_id = str(fila['evaluacion_id']) if fila.get('evaluacion_id') else None
    estado = fila['estado']
    traza = {
        'request_id': str(fila['request_id']) if fila.get('request_id') else None,
        'correlation_id': str(fila['correlation_id']) if fila.get('correlation_id') else None,
        'execution_id': str(fila['execution_id']) if fila.get('execution_id') else None,
        'trabajo_id': trabajo_id,
    }
    if evaluacion_id:
        traza['evaluacion_id'] = evaluacion_id
    resultado = None
    if incluir_resultado and estado == 'completado':
        if evaluacion_id:
            resultado = _cargar_resultado_evaluacion(con, fila['evaluacion_id'])
        elif fila.get('resultado_respaldo') is not None:
            resultado = fila['resultado_respaldo']
    salida = {
        'trabajo_id': trabajo_id,
        'estado': estado,
        'reutilizado': bool(reutilizado),
        'evaluacion_id': evaluacion_id,
        'evaluacion_objetivo_id': str(fila['evaluacion_objetivo_id']),
        'trazabilidad': traza,
        'creado_en': serializar(fila.get('creado_en')),
        'actualizado_en': serializar(fila.get('actualizado_en')),
        'iniciado_en': serializar(fila.get('iniciado_en')),
        'finalizado_en': serializar(fila.get('finalizado_en')),
        'latido_en': serializar(fila.get('latido_en')),
        'expira_cola_en': serializar(fila.get('expira_cola_en')),
        'duracion_segundos': fila.get('duracion_segundos'),
        'intentos': fila.get('intentos', 0),
        'max_intentos': fila.get('max_intentos', 1),
        'tiempo_maximo_segundos': fila.get('tiempo_maximo_segundos'),
        'cancelacion_solicitada': bool(fila.get('cancelacion_solicitada')),
        'cancelacion_solicitada_en': serializar(fila.get('cancelacion_solicitada_en')),
        'consulta_url': f'/api/evaluaciones/asincronas/{trabajo_id}',
        'cancelar_url': f'/api/evaluaciones/asincronas/{trabajo_id}/cancelar',
        'reporte_url': f'/api/experimento/evaluaciones/{evaluacion_id}/reporte' if evaluacion_id else None,
        'codigo_error': fila.get('codigo_error'),
        'error': fila.get('error'),
        'detalle_estado': fila.get('detalle_estado'),
        'resultado': resultado,
    }
    if incluir_eventos:
        with con.cursor(row_factory=dict_row) as cur:
            eventos = cur.execute(
                sql_entorno('''SELECT id, estado, creado_en, detalle
                    FROM gestitel_experimental.trabajos_evaluacion_eventos
                    WHERE trabajo_id=%s ORDER BY id ASC'''),
                (fila['id'],),
            ).fetchall()
        salida['eventos'] = serializar(eventos)
    return salida


def crear_trabajo(datos, *, actor, clave_idempotencia=None, trazabilidad=None):
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 200:
        raise ValueError('Identidad autorizada inválida.')
    actor = actor.strip()
    if modo() == 'vps' and not clave_idempotencia:
        raise ValueError('Idempotency-Key es obligatorio para registrar evaluaciones asíncronas en VPS.')
    clave = validar_clave_idempotencia(clave_idempotencia)
    entrada = validar_entrada_asincrona(datos)
    huella = huella_entrada(entrada)
    traza = _validar_trazabilidad(trazabilidad)
    cfg = configuracion_asincrona()
    clave_hash = hash_clave_idempotencia(actor, clave) if clave else None
    try:
        with conectar() as con:
            con.execute('SELECT pg_advisory_xact_lock(%s)', (CANDADO_ADMISION_COLA,))
            with con.cursor(row_factory=dict_row) as cur:
                if clave_hash is not None:
                    idem = cur.execute(
                        sql_entorno('''SELECT * FROM gestitel_experimental.trabajos_idempotencia
                            WHERE actor=%s AND clave_idempotencia_hash=%s'''),
                        (actor, clave_hash),
                    ).fetchone()
                    if idem:
                        if idem['huella_entrada'] != huella:
                            raise ConflictoIdempotencia(
                                'La clave de idempotencia ya fue utilizada con una solicitud diferente.'
                            )
                        previo = cur.execute(
                            sql_entorno('SELECT * FROM gestitel_experimental.trabajos_evaluacion WHERE id=%s'),
                            (idem['trabajo_id'],),
                        ).fetchone()
                        if previo:
                            return _formatear_trabajo(con, previo, reutilizado=True, incluir_eventos=False)
                        return _formatear_desde_idempotencia(con, idem)
                    previo = cur.execute(
                        sql_entorno('''SELECT * FROM gestitel_experimental.trabajos_evaluacion
                            WHERE actor=%s AND clave_idempotencia_hash=%s'''),
                        (actor, clave_hash),
                    ).fetchone()
                    if previo:
                        if previo['huella_entrada'] != huella:
                            raise ConflictoIdempotencia(
                                'La clave de idempotencia ya fue utilizada con una solicitud diferente.'
                            )
                        return _formatear_trabajo(con, previo, reutilizado=True, incluir_eventos=False)
                activos = cur.execute(
                    sql_entorno('''SELECT count(*) AS total
                        FROM gestitel_experimental.trabajos_evaluacion
                        WHERE estado IN ('pendiente', 'en_curso')'''),
                ).fetchone()['total']
                if activos >= cfg['max_cola']:
                    raise ColaLlena(
                        f"La cola de evaluaciones asíncronas alcanzó su límite ({cfg['max_cola']}). Intenta más tarde."
                    )
                if clave_hash is not None:
                    total_idem = cur.execute(
                        sql_entorno('SELECT count(*) AS total FROM gestitel_experimental.trabajos_idempotencia')
                    ).fetchone()['total']
                    if total_idem >= cfg['max_idempotencia']:
                        # Primero purgar únicamente claves ya expiradas; jamás eliminar claves vigentes.
                        cur.execute(
                            sql_entorno('''DELETE FROM gestitel_experimental.trabajos_idempotencia i
                                WHERE i.expira_en < now()
                                  AND NOT EXISTS (
                                      SELECT 1 FROM gestitel_experimental.trabajos_evaluacion t
                                      WHERE t.id = i.trabajo_id AND t.estado IN ('pendiente', 'en_curso')
                                  )''')
                        )
                        total_idem = cur.execute(
                            sql_entorno('SELECT count(*) AS total FROM gestitel_experimental.trabajos_idempotencia')
                        ).fetchone()['total']
                        if total_idem >= cfg['max_idempotencia']:
                            raise RegistroIdempotenciaLleno(
                                f"El registro durable de idempotencia alcanzó su capacidad máxima ({cfg['max_idempotencia']}) "
                                "con claves vigentes. Intenta más tarde."
                            )
                trabajo_id = uuid.uuid4()
                evaluacion_objetivo_id = uuid.uuid4()
                traza_completa = dict(traza, trabajo_id=str(trabajo_id))
                fila = cur.execute(
                    sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion (
                        id, evaluacion_objetivo_id, estado, actor, clave_idempotencia_hash,
                        huella_entrada, entrada, trazabilidad, request_id, correlation_id,
                        execution_id, max_intentos, tiempo_maximo_segundos, expira_cola_en, detalle_estado
                    ) VALUES (
                        %s, %s, 'pendiente', %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, now() + make_interval(secs => %s), %s
                    ) RETURNING *'''),
                    (
                        trabajo_id,
                        evaluacion_objetivo_id,
                        actor,
                        clave_hash,
                        huella,
                        Jsonb(entrada),
                        Jsonb(traza_completa),
                        uuid.UUID(traza['request_id']),
                        uuid.UUID(traza['correlation_id']) if traza['correlation_id'] else None,
                        uuid.UUID(traza['execution_id']) if traza['execution_id'] else None,
                        cfg['max_intentos'],
                        cfg['tiempo_maximo_segundos'],
                        cfg['max_espera_cola_segundos'],
                        'Trabajo registrado en cola esperando al worker independiente.',
                    ),
                ).fetchone()
                if clave_hash is not None:
                    cur.execute(
                        sql_entorno('''INSERT INTO gestitel_experimental.trabajos_idempotencia (
                            actor, clave_idempotencia_hash, huella_entrada, trabajo_id,
                            evaluacion_objetivo_id, estado_final, expira_en
                        ) VALUES (
                            %s, %s, %s, %s, %s, 'pendiente', now() + make_interval(hours => %s)
                        )'''),
                        (actor, clave_hash, huella, trabajo_id, evaluacion_objetivo_id, cfg['idempotencia_horas']),
                    )
                cur.execute(
                    sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                        (trabajo_id, estado, detalle) VALUES (%s, 'pendiente', %s)'''),
                    (trabajo_id, 'Trabajo registrado en cola.'),
                )
            return _formatear_trabajo(con, fila, reutilizado=False, incluir_eventos=False)
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo registrar el trabajo en PostgreSQL.') from exc


def obtener_trabajo(trabajo_id, *, actor=None):
    identificador = _uuid_o_error(trabajo_id)
    try:
        with conectar() as con:
            with con.cursor(row_factory=dict_row) as cur:
                fila = cur.execute(
                    sql_entorno('SELECT * FROM gestitel_experimental.trabajos_evaluacion WHERE id=%s'),
                    (identificador,),
                ).fetchone()
                if fila:
                    if actor is not None and fila['actor'] != actor:
                        raise AccesoDenegadoTrabajo('La identidad autorizada no tiene permiso sobre este trabajo.')
                    return _formatear_trabajo(con, fila, reutilizado=False, incluir_eventos=True)
                # Si el historial detallado fue purgado pero la clave sigue vigente, permitir consulta por trabajo_id.
                idem = cur.execute(
                    sql_entorno('SELECT * FROM gestitel_experimental.trabajos_idempotencia WHERE trabajo_id=%s'),
                    (identificador,),
                ).fetchone()
                if idem:
                    if actor is not None and idem['actor'] != actor:
                        raise AccesoDenegadoTrabajo('La identidad autorizada no tiene permiso sobre este trabajo.')
                    salida = _formatear_desde_idempotencia(con, idem)
                    salida['reutilizado'] = False
                    salida['eventos'] = []
                    return salida
            raise TrabajoNoEncontrado('Trabajo de evaluación no encontrado.')
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo consultar el trabajo en PostgreSQL.') from exc


def listar_trabajos(limite=50, *, actor=None):
    limite = max(1, min(int(limite), 100))
    try:
        with conectar() as con:
            with con.cursor(row_factory=dict_row) as cur:
                if actor is not None:
                    filas = cur.execute(
                        sql_entorno('''SELECT * FROM gestitel_experimental.trabajos_evaluacion
                            WHERE actor=%s ORDER BY creado_en DESC LIMIT %s'''),
                        (actor, limite),
                    ).fetchall()
                else:
                    filas = cur.execute(
                        sql_entorno('''SELECT * FROM gestitel_experimental.trabajos_evaluacion
                            ORDER BY creado_en DESC LIMIT %s'''),
                        (limite,),
                    ).fetchall()
            return [_formatear_trabajo(con, fila, incluir_resultado=False) for fila in filas]
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo listar trabajos en PostgreSQL.') from exc


def solicitar_cancelacion(trabajo_id, *, actor=None):
    identificador = _uuid_o_error(trabajo_id)
    try:
        with conectar() as con:
            with con.cursor(row_factory=dict_row) as cur:
                fila = cur.execute(
                    sql_entorno('SELECT * FROM gestitel_experimental.trabajos_evaluacion WHERE id=%s FOR UPDATE'),
                    (identificador,),
                ).fetchone()
                if not fila:
                    raise TrabajoNoEncontrado('Trabajo de evaluación no encontrado.')
                if actor is not None and fila['actor'] != actor:
                    raise AccesoDenegadoTrabajo('La identidad autorizada no tiene permiso para cancelar este trabajo.')
                estado = fila['estado']
                if estado == 'pendiente':
                    fila = cur.execute(
                        sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                            SET estado='cancelado', cancelacion_solicitada=true,
                                cancelacion_solicitada_en=now(), finalizado_en=now(),
                                actualizado_en=now(),
                                detalle_estado='Trabajo pendiente cancelado antes de iniciar inferencia.'
                            WHERE id=%s RETURNING *'''),
                        (identificador,),
                    ).fetchone()
                    _sincronizar_idempotencia(con, identificador, 'cancelado')
                    cur.execute(
                        sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                            (trabajo_id, estado, detalle) VALUES (%s, 'cancelado', %s)'''),
                        (identificador, 'Cancelado en cola antes de iniciar inferencia.'),
                    )
                    payload = _formatear_trabajo(con, fila, incluir_eventos=True)
                    payload.update(
                        cancelacion_remota_confirmada=True,
                        inferencia_iniciada=False,
                        mensaje='Trabajo pendiente cancelado antes de iniciar la inferencia.',
                    )
                    return payload, 200
                if estado == 'en_curso':
                    fila = cur.execute(
                        sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                            SET cancelacion_solicitada=true,
                                cancelacion_solicitada_en=COALESCE(cancelacion_solicitada_en, now()),
                                actualizado_en=now(),
                                detalle_estado='Cancelación solicitada con inferencia en curso; no se garantiza detención remota en Ollama.'
                            WHERE id=%s RETURNING *'''),
                        (identificador,),
                    ).fetchone()
                    cur.execute(
                        sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                            (trabajo_id, estado, detalle) VALUES (%s, 'cancelacion_solicitada', %s)'''),
                        (
                            identificador,
                            'Cancelación solicitada; inferencia ya en curso en el worker/Ollama.',
                        ),
                    )
                    payload = _formatear_trabajo(con, fila, incluir_eventos=True)
                    payload.update(
                        cancelacion_remota_confirmada=False,
                        inferencia_iniciada=True,
                        mensaje=(
                            'Cancelación solicitada; la inferencia ya está en curso y no se garantiza su '
                            'detención remota en Ollama. Solo se detuvo la espera; conciliar el estado final '
                            'del trabajo antes de reenviar.'
                        ),
                    )
                    return payload, 202
                payload = _formatear_trabajo(con, fila, incluir_eventos=True)
                payload.update(
                    cancelacion_remota_confirmada=(estado == 'cancelado'),
                    inferencia_iniciada=(estado != 'cancelado'),
                    mensaje=f'El trabajo ya estaba en estado terminal ({estado}); no se modificó.',
                )
                return payload, 200
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo actualizar la cancelación en PostgreSQL.') from exc


def expirar_trabajos_en_cola(worker_id=None):
    """Marca como fallidos los trabajos pendientes que superaron su tiempo máximo en cola."""
    expirados = []
    with conectar() as con:
        with con.cursor(row_factory=dict_row) as cur:
            filas = cur.execute(
                sql_entorno('''SELECT id FROM gestitel_experimental.trabajos_evaluacion
                    WHERE estado='pendiente' AND expira_cola_en IS NOT NULL AND expira_cola_en <= now()
                    FOR UPDATE SKIP LOCKED''')
            ).fetchall()
            for fila in filas:
                tid = fila['id']
                cur.execute(
                    sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                        SET estado='fallido', finalizado_en=now(), actualizado_en=now(),
                            codigo_error='tiempo_cola_excedido',
                            error='El trabajo superó el tiempo máximo de espera en cola antes de iniciar la inferencia.',
                            detalle_estado='Expirado en cola sin iniciar inferencia.'
                        WHERE id=%s AND estado='pendiente' '''),
                    (tid,),
                )
                _sincronizar_idempotencia(con, tid, 'fallido')
                cur.execute(
                    sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                        (trabajo_id, estado, worker_id, detalle) VALUES (%s, 'fallido', %s, %s)'''),
                    (tid, worker_id, 'tiempo_cola_excedido: expirado antes de iniciar inferencia.'),
                )
                expirados.append(str(tid))
    return expirados


def reclamar_siguiente_trabajo(worker_id, arrendamiento_segundos=None):
    cfg = configuracion_asincrona()
    arrendamiento = cfg['arrendamiento_segundos'] if arrendamiento_segundos is None else int(arrendamiento_segundos)
    expirar_trabajos_en_cola(worker_id=worker_id)
    with conectar() as con:
        try:
            with con.transaction():
                con.execute('SELECT pg_advisory_xact_lock(%s)', (CANDADO_RECLAMO_TRABAJO,))
                with con.cursor(row_factory=dict_row) as cur:
                    activo = cur.execute(
                        sql_entorno("SELECT 1 FROM gestitel_experimental.trabajos_evaluacion WHERE estado='en_curso' LIMIT 1")
                    ).fetchone()
                    if activo:
                        return None
                    candidato = cur.execute(
                        sql_entorno('''SELECT id FROM gestitel_experimental.trabajos_evaluacion
                            WHERE estado='pendiente'
                              AND (expira_cola_en IS NULL OR expira_cola_en > now())
                            ORDER BY creado_en ASC, id ASC
                            FOR UPDATE SKIP LOCKED LIMIT 1''')
                    ).fetchone()
                    if not candidato:
                        return None
                    fila = cur.execute(
                        sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                            SET estado='en_curso', worker_id=%s, iniciado_en=now(),
                                latido_en=now(), expira_en=now() + make_interval(secs => %s),
                                actualizado_en=now(), intentos=intentos+1,
                                detalle_estado='Evaluación en ejecución en worker independiente.'
                            WHERE id=%s AND estado='pendiente'
                            RETURNING *'''),
                        (worker_id, arrendamiento, candidato['id']),
                    ).fetchone()
                    if not fila:
                        return None
                    _sincronizar_idempotencia(con, fila['id'], 'en_curso')
                    cur.execute(
                        sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                            (trabajo_id, estado, worker_id, detalle) VALUES (%s, 'en_curso', %s, %s)'''),
                        (fila['id'], worker_id, 'Trabajo reclamado por el worker.'),
                    )
                    return dict(fila)
        except psycopg.errors.UniqueViolation:
            return None


def renovar_latido(trabajo_id, worker_id, arrendamiento_segundos=None):
    cfg = configuracion_asincrona()
    arrendamiento = cfg['arrendamiento_segundos'] if arrendamiento_segundos is None else int(arrendamiento_segundos)
    identificador = _uuid_o_error(trabajo_id)
    try:
        with conectar() as con:
            fila = con.execute(
                sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                    SET latido_en=now(), expira_en=now() + make_interval(secs => %s), actualizado_en=now()
                    WHERE id=%s AND estado='en_curso' AND worker_id=%s
                      AND EXTRACT(EPOCH FROM (now() - iniciado_en)) <= tiempo_maximo_segundos
                    RETURNING id'''),
                (arrendamiento, identificador, worker_id),
            ).fetchone()
            return bool(fila)
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo renovar el latido del trabajo.') from exc


def cancelacion_pedida(trabajo_id):
    identificador = _uuid_o_error(trabajo_id)
    try:
        with conectar() as con:
            fila = con.execute(
                sql_entorno('SELECT cancelacion_solicitada FROM gestitel_experimental.trabajos_evaluacion WHERE id=%s'),
                (identificador,),
            ).fetchone()
            return bool(fila and fila[0])
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo consultar estado de cancelación.') from exc


def marcar_cancelado_antes_inferencia(trabajo_id, worker_id):
    identificador = _uuid_o_error(trabajo_id)
    try:
        with conectar() as con:
            fila = con.execute(
                sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                    SET estado='cancelado', finalizado_en=now(), actualizado_en=now(),
                        detalle_estado='Cancelado por el worker antes de invocar la inferencia en Ollama.'
                    WHERE id=%s AND estado='en_curso' AND worker_id=%s
                    RETURNING id'''),
                (identificador, worker_id),
            ).fetchone()
            if fila:
                _sincronizar_idempotencia(con, identificador, 'cancelado')
                con.execute(
                    sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                        (trabajo_id, estado, worker_id, detalle) VALUES (%s, 'cancelado', %s, %s)'''),
                    (identificador, worker_id, 'Detenido antes de iniciar inferencia en Ollama.'),
                )
            return bool(fila)
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo registrar cancelación del trabajo.') from exc


def _conciliar_en_conexion(con, fila, worker_id=None, motivo='', codigo_error='worker_interrumpido', error_msg=None):
    objetivo_id = fila['evaluacion_objetivo_id']
    existe_eval = con.execute(
        sql_entorno('SELECT id FROM gestitel_experimental.evaluaciones WHERE id=%s'),
        (objetivo_id,),
    ).fetchone()
    if existe_eval:
        detalle = motivo or (
            'Conciliado automáticamente: la evaluación ya existía en PostgreSQL '
            'tras caída o pérdida de respuesta del worker.'
        )
        con.execute(
            sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                SET estado='completado', evaluacion_id=%s, finalizado_en=COALESCE(finalizado_en, now()),
                    actualizado_en=now(), codigo_error=NULL, error=NULL, detalle_estado=%s
                WHERE id=%s AND estado='en_curso' '''),
            (objetivo_id, detalle, fila['id']),
        )
        _sincronizar_idempotencia(con, fila['id'], 'completado', evaluacion_id=objetivo_id)
        con.execute(
            sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                (trabajo_id, estado, worker_id, detalle) VALUES (%s, 'conciliado_completado', %s, %s)'''),
            (fila['id'], worker_id, detalle),
        )
        return 'conciliado'
    error_texto = error_msg or (
        'El worker se detuvo o agotó el arrendamiento durante la evaluación. '
        'No se reintenta automáticamente para evitar efectos inciertos o evaluaciones duplicadas.'
    )
    detalle = motivo or 'Interrumpido tras caída del worker o vencimiento del arrendamiento.'
    con.execute(
        sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
            SET estado='interrumpido', finalizado_en=now(), actualizado_en=now(),
                codigo_error=%s, error=%s, detalle_estado=%s
            WHERE id=%s AND estado='en_curso' '''),
        (codigo_error[:80], error_texto[:500], detalle[:500], fila['id']),
    )
    _sincronizar_idempotencia(con, fila['id'], 'interrumpido')
    con.execute(
        sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
            (trabajo_id, estado, worker_id, detalle) VALUES (%s, 'interrumpido', %s, %s)'''),
        (fila['id'], worker_id, detalle[:500]),
    )
    return 'interrumpido'


def completar_trabajo_atomico(trabajo_id, worker_id, resultado, duracion=0.0, procedencia='ollama_experimental'):
    """Guarda la evaluación (y planes/actividades) y completa el trabajo en una sola transacción."""
    identificador = _uuid_o_error(trabajo_id)
    try:
        with conectar() as con:
            with con.cursor(row_factory=dict_row) as cur:
                fila = cur.execute(
                    sql_entorno('SELECT * FROM gestitel_experimental.trabajos_evaluacion WHERE id=%s FOR UPDATE'),
                    (identificador,),
                ).fetchone()
                if not fila:
                    raise TrabajoNoEncontrado('Trabajo no encontrado al completar.')
                if fila['estado'] == 'completado' and fila.get('evaluacion_id'):
                    return str(fila['evaluacion_id'])
                if fila['estado'] != 'en_curso' or fila['worker_id'] != worker_id:
                    raise RuntimeError('El trabajo ya no pertenece a este worker.')
                objetivo_id = str(fila['evaluacion_objetivo_id'])
                resultado = dict(resultado)
                resultado['evaluacion_id'] = objetivo_id
                ya_guardada = cur.execute(
                    sql_entorno('SELECT id FROM gestitel_experimental.evaluaciones WHERE id=%s'),
                    (fila['evaluacion_objetivo_id'],),
                ).fetchone()
                if ya_guardada:
                    evaluacion_id = str(ya_guardada['id'])
                else:
                    evaluacion_id = gestion.guardar_evaluacion_en_conexion(
                        con, resultado, duracion=duracion, procedencia=procedencia
                    )
                detalle = (
                    'Evaluación completada y persistida; la solicitud de cancelación llegó con la inferencia ya iniciada.'
                    if fila.get('cancelacion_solicitada')
                    else 'Evaluación completada y persistida atómicamente en PostgreSQL.'
                )
                cur.execute(
                    sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                        SET estado='completado', evaluacion_id=%s, finalizado_en=now(),
                            actualizado_en=now(), latido_en=now(), duracion_segundos=%s,
                            codigo_error=NULL, error=NULL, detalle_estado=%s
                        WHERE id=%s AND estado='en_curso' AND worker_id=%s'''),
                    (uuid.UUID(evaluacion_id), float(duracion), detalle, identificador, worker_id),
                )
                _sincronizar_idempotencia(con, identificador, 'completado', evaluacion_id=uuid.UUID(evaluacion_id))
                cur.execute(
                    sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                        (trabajo_id, estado, worker_id, detalle) VALUES (%s, 'completado', %s, %s)'''),
                    (identificador, worker_id, detalle),
                )
                return evaluacion_id
    except psycopg.Error as exc:
        raise BaseNoDisponible('Error de persistencia atómica en PostgreSQL.') from exc


def completar_trabajo_respaldo(trabajo_id, worker_id, resultado, duracion=0.0):
    """Completa un trabajo con exigir_ia=false sin escribir una evaluación ficticia en evaluaciones."""
    identificador = _uuid_o_error(trabajo_id)
    detalle = 'Completado con reglas locales de respaldo (exigir_ia=false); sin persistencia en evaluaciones IA.'
    try:
        with conectar() as con:
            fila = con.execute(
                sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                    SET estado='completado', resultado_respaldo=%s, finalizado_en=now(),
                        actualizado_en=now(), latido_en=now(), duracion_segundos=%s,
                        codigo_error=NULL, error=NULL, detalle_estado=%s
                    WHERE id=%s AND estado='en_curso' AND worker_id=%s
                    RETURNING id'''),
                (Jsonb(resultado), float(duracion), detalle, identificador, worker_id),
            ).fetchone()
            if fila:
                _sincronizar_idempotencia(con, identificador, 'completado')
                con.execute(
                    sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                        (trabajo_id, estado, worker_id, detalle) VALUES (%s, 'completado', %s, %s)'''),
                    (identificador, worker_id, detalle),
                )
            return bool(fila)
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo guardar el resultado de respaldo en PostgreSQL.') from exc


def marcar_interrumpido(trabajo_id, worker_id, codigo_error, mensaje_error, duracion=None):
    """Marca un trabajo como interrumpido cuando la inferencia remota quedó en estado incierto."""
    identificador = _uuid_o_error(trabajo_id)
    try:
        with conectar() as con:
            with con.cursor(row_factory=dict_row) as cur:
                fila = cur.execute(
                    sql_entorno('SELECT * FROM gestitel_experimental.trabajos_evaluacion WHERE id=%s FOR UPDATE'),
                    (identificador,),
                ).fetchone()
                if not fila or fila['estado'] != 'en_curso':
                    return None
                if duracion is not None:
                    cur.execute(
                        sql_entorno('UPDATE gestitel_experimental.trabajos_evaluacion SET duracion_segundos=%s WHERE id=%s'),
                        (float(duracion), identificador),
                    )
                return _conciliar_en_conexion(
                    con, fila, worker_id=worker_id,
                    motivo=f'{codigo_error}: espera local detenida sin garantía de cancelación remota.',
                    codigo_error=str(codigo_error or 'interrumpido'),
                    error_msg=str(mensaje_error or 'Ejecución interrumpida en estado incierto.'),
                )
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo marcar la interrupción del trabajo en PostgreSQL.') from exc


def marcar_fallido(trabajo_id, worker_id, codigo_error, mensaje_error, duracion=None):
    """Marca un trabajo como fallido, conciliando primero si la evaluación ya existe en PostgreSQL."""
    identificador = _uuid_o_error(trabajo_id)
    mensaje_limpio = str(mensaje_error or 'Error durante la evaluación.').strip()[:500]
    codigo_limpio = str(codigo_error or 'error_inferencia').strip()[:80]
    try:
        with conectar() as con:
            with con.cursor(row_factory=dict_row) as cur:
                fila = cur.execute(
                    sql_entorno('SELECT * FROM gestitel_experimental.trabajos_evaluacion WHERE id=%s FOR UPDATE'),
                    (identificador,),
                ).fetchone()
                if not fila or fila['estado'] != 'en_curso':
                    return None
                existe_eval = cur.execute(
                    sql_entorno('SELECT id FROM gestitel_experimental.evaluaciones WHERE id=%s'),
                    (fila['evaluacion_objetivo_id'],),
                ).fetchone()
                if existe_eval:
                    return _conciliar_en_conexion(
                        con, fila, worker_id=worker_id,
                        motivo='Conciliado tras error posterior a la persistencia: la evaluación ya existe en PostgreSQL.',
                    )
                cur.execute(
                    sql_entorno('''UPDATE gestitel_experimental.trabajos_evaluacion
                        SET estado='fallido', finalizado_en=now(), actualizado_en=now(),
                            duracion_segundos=COALESCE(%s, duracion_segundos),
                            codigo_error=%s, error=%s, detalle_estado=%s
                        WHERE id=%s AND estado='en_curso' '''),
                    (duracion, codigo_limpio, mensaje_limpio, f'Trabajo fallido ({codigo_limpio}).', identificador),
                )
                _sincronizar_idempotencia(con, identificador, 'fallido')
                cur.execute(
                    sql_entorno('''INSERT INTO gestitel_experimental.trabajos_evaluacion_eventos
                        (trabajo_id, estado, worker_id, detalle) VALUES (%s, 'fallido', %s, %s)'''),
                    (identificador, worker_id, f'{codigo_limpio}: {mensaje_limpio}'[:500]),
                )
                return 'fallido'
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo marcar el fallo del trabajo en PostgreSQL.') from exc


def recuperar_trabajos_interrumpidos(*, todos_en_curso=False, worker_id=None):
    """Recupera trabajos tras caída del worker o vencimiento y expira trabajos vencidos en cola."""
    expirados_cola = expirar_trabajos_en_cola(worker_id=worker_id)
    condicion = "estado='en_curso'" if todos_en_curso else "estado='en_curso' AND expira_en <= now()"
    conciliados, interrumpidos = [], []
    try:
        with conectar() as con:
            with con.cursor(row_factory=dict_row) as cur:
                filas = cur.execute(
                    sql_entorno(f'''SELECT * FROM gestitel_experimental.trabajos_evaluacion
                        WHERE {condicion} FOR UPDATE SKIP LOCKED''')
                ).fetchall()
                for fila in filas:
                    resultado = _conciliar_en_conexion(con, fila, worker_id=worker_id)
                    if resultado == 'conciliado':
                        conciliados.append(str(fila['id']))
                    else:
                        interrumpidos.append(str(fila['id']))
        return {'conciliados': conciliados, 'interrumpidos': interrumpidos, 'expirados_cola': expirados_cola}
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo ejecutar recuperación de trabajos en PostgreSQL.') from exc


def purgar_historial_trabajos(max_historial=None, retencion_horas=None, max_idempotencia=None):
    """Purga trabajos terminales antiguos conservando claves de idempotencia vigentes y evaluaciones."""
    cfg = configuracion_asincrona()
    tope = cfg['max_historial'] if max_historial is None else int(max_historial)
    horas = cfg['retencion_horas'] if retencion_horas is None else int(retencion_horas)
    tope_idem = cfg['max_idempotencia'] if max_idempotencia is None else int(max_idempotencia)
    try:
        with conectar() as con:
            eliminados = con.execute(
                sql_entorno('''WITH terminales AS (
                        SELECT id, finalizado_en,
                               row_number() OVER (ORDER BY COALESCE(finalizado_en, creado_en) DESC, id DESC) AS rn
                        FROM gestitel_experimental.trabajos_evaluacion
                        WHERE estado IN ('completado', 'fallido', 'interrumpido', 'cancelado')
                    )
                    DELETE FROM gestitel_experimental.trabajos_evaluacion t
                    USING terminales x
                    WHERE t.id = x.id
                      AND (x.rn > %s OR COALESCE(x.finalizado_en, t.creado_en) < now() - make_interval(hours => %s))
                    RETURNING t.id'''),
                (tope, horas),
            ).fetchall()
            # Purgar únicamente claves de idempotencia cuya ventana explícita expiró (reforzado además por RLS).
            con.execute(
                sql_entorno('''DELETE FROM gestitel_experimental.trabajos_idempotencia i
                    WHERE i.expira_en < now()
                      AND NOT EXISTS (
                          SELECT 1 FROM gestitel_experimental.trabajos_evaluacion t
                          WHERE t.id = i.trabajo_id AND t.estado IN ('pendiente', 'en_curso')
                      )''')
            )
            return len(eliminados)
    except psycopg.Error as exc:
        raise BaseNoDisponible('No se pudo purgar el historial de trabajos en PostgreSQL.') from exc
