"""Worker independiente de evaluaciones asíncronas sobre PostgreSQL.

Ejecuta exactamente una evaluación activa a la vez (compartiendo exclusión
global en PostgreSQL con POST /api/evaluar y la UI nativa), aplica límite
efectivo de tiempo en embeddings y llamadas Ollama, renueva latidos y
concilia/recupera trabajos interrumpidos sin reintentos ciegos.
"""
import argparse
import logging
import os
from pathlib import Path
import signal
import socket
import threading
import time

import psycopg

from config import TiempoTrabajoExcedido, plazo_ejecucion
from db.entorno import base, modo, secreto, validar_dsn
from db.repositorio import BaseNoDisponible
from skills.evaluacion_riesgo import evaluar_riesgo
import trabajos

logger = logging.getLogger('pims.worker_riesgos')
ARCHIVO_SALUD = Path(os.getenv('PIMS_WORKER_HEALTH_FILE', '/tmp/worker_riesgos.vivo'))


def _configurar_logs():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(name)s %(message)s',
    )


def _registrar_salud():
    try:
        ARCHIVO_SALUD.write_text(f'{time.time():.3f}\n', encoding='utf-8')
    except OSError:
        pass


def verificar_salud(max_antiguedad=None):
    cfg = trabajos.configuracion_asincrona()
    limite = max(30.0, cfg['arrendamiento_segundos'] * 1.5) if max_antiguedad is None else float(max_antiguedad)
    try:
        marca = float(ARCHIVO_SALUD.read_text(encoding='utf-8').strip())
    except (OSError, ValueError):
        return False
    return (time.time() - marca) <= limite


def validar_entorno_worker():
    if modo() == 'vps':
        if secreto('PIMS_DATABASE_ADMIN_URL'):
            raise ValueError('El worker VPS no admite credenciales de mantenimiento.')
        url = secreto('PIMS_DATABASE_URL')
        if not url:
            raise ValueError('Configura PIMS_DATABASE_URL o PIMS_DATABASE_URL_FILE para el worker.')
        validar_dsn(url)


def adquirir_candado_worker():
    url = secreto('PIMS_DATABASE_URL')
    if not url:
        raise BaseNoDisponible('Configura PIMS_DATABASE_URL para el worker de riesgos.')
    validar_dsn(url)
    con = psycopg.connect(
        url, connect_timeout=5, autocommit=True,
        keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=3,
    )
    try:
        if con.info.dbname != base():
            raise BaseNoDisponible('El worker solo puede conectarse a su base autorizada.')
        obtenido = con.execute(
            'SELECT pg_try_advisory_lock(%s)', (trabajos.CANDADO_WORKER_EXCLUSIVO,)
        ).fetchone()[0]
        if not obtenido:
            con.close()
            raise RuntimeError('Otro worker de riesgos ya está activo sobre PostgreSQL.')
        return con
    except Exception:
        con.close()
        raise


def _armar_trazabilidad(trabajo):
    traza = dict(trabajo.get('trazabilidad') or {})
    for campo in ('request_id', 'correlation_id', 'execution_id'):
        if trabajo.get(campo):
            traza[campo] = str(trabajo[campo])
    traza['trabajo_id'] = str(trabajo['id'])
    traza['evaluacion_id'] = str(trabajo['evaluacion_objetivo_id'])
    return {k: v for k, v in traza.items() if v is not None}


def procesar_trabajo(trabajo, worker_id, *, evaluador=None, latido_segundos=None, arrendamiento_segundos=None):
    """Ejecuta un trabajo ya reclamado en estado en_curso reutilizando evaluar_riesgo."""
    cfg = trabajos.configuracion_asincrona()
    trabajo_id = str(trabajo['id'])
    objetivo_id = str(trabajo['evaluacion_objetivo_id'])
    entrada = dict(trabajo['entrada'])
    evaluar = evaluar_riesgo if evaluador is None else evaluador
    intervalo_latido = cfg['latido_segundos'] if latido_segundos is None else float(latido_segundos)
    arrendamiento = cfg['arrendamiento_segundos'] if arrendamiento_segundos is None else int(arrendamiento_segundos)
    tiempo_maximo = float(trabajo.get('tiempo_maximo_segundos') or cfg['tiempo_maximo_segundos'])

    if trabajos.cancelacion_pedida(trabajo_id):
        trabajos.marcar_cancelado_antes_inferencia(trabajo_id, worker_id)
        logger.info('Trabajo %s cancelado antes de iniciar inferencia.', trabajo_id)
        return 'cancelado'

    detener_latido = threading.Event()
    perdida_arrendamiento = threading.Event()

    def bucle_latido():
        while not detener_latido.wait(intervalo_latido):
            _registrar_salud()
            try:
                vivo = trabajos.renovar_latido(trabajo_id, worker_id, arrendamiento_segundos=arrendamiento)
                if not vivo:
                    perdida_arrendamiento.set()
                    return
            except BaseNoDisponible:
                logger.warning('Error transitorio renovando latido del trabajo %s.', trabajo_id)

    hilo_latido = threading.Thread(target=bucle_latido, name=f'latido-{trabajo_id[:8]}', daemon=True)
    hilo_latido.start()
    inicio = time.monotonic()
    try:
        with plazo_ejecucion(tiempo_maximo):
            resultado = evaluar(
                descripcion=entrada['descripcion'],
                probabilidad=entrada['probabilidad'],
                impacto=entrada['impacto'],
                categorias=entrada.get('categorias'),
                rol_privacidad=entrada.get('rol_privacidad', 'no_definido'),
                modelo=entrada.get('modelo'),
                evaluacion_id=objetivo_id,
            )
        duracion = round(time.monotonic() - inicio, 3)
        resultado = dict(resultado)
        resultado['evaluacion_id'] = objetivo_id
        resultado['trazabilidad'] = _armar_trazabilidad(trabajo)
    except TiempoTrabajoExcedido as exc:
        duracion = round(time.monotonic() - inicio, 3)
        logger.warning('Tiempo máximo excedido en trabajo %s (inferencia_iniciada=%s).', trabajo_id, exc.inferencia_iniciada)
        if exc.inferencia_iniciada:
            estado_final = trabajos.marcar_interrumpido(
                trabajo_id, worker_id, 'tiempo_maximo_excedido', str(exc), duracion=duracion,
            )
            return 'completado' if estado_final == 'conciliado' else 'interrumpido'
        trabajos.marcar_fallido(
            trabajo_id, worker_id, 'tiempo_maximo_excedido', str(exc), duracion=duracion,
        )
        return 'fallido'
    except Exception as exc:
        duracion = round(time.monotonic() - inicio, 3)
        logger.warning('Fallo durante la evaluación del trabajo %s: %s', trabajo_id, type(exc).__name__)
        trabajos.marcar_fallido(
            trabajo_id, worker_id, 'error_inferencia',
            'Error interno durante la evaluación de riesgos.', duracion=duracion,
        )
        return 'fallido'
    finally:
        detener_latido.set()
        hilo_latido.join(timeout=5)

    if perdida_arrendamiento.is_set():
        logger.warning('El trabajo %s superó tiempo máximo o perdió arrendamiento antes de persistir.', trabajo_id)
        estado_final = trabajos.marcar_interrumpido(
            trabajo_id, worker_id, 'tiempo_maximo_excedido',
            'El trabajo superó el tiempo máximo permitido o perdió el arrendamiento; '
            'la inferencia remota pudo continuar y no se reintenta automáticamente.',
            duracion=duracion,
        )
        return 'completado' if estado_final == 'conciliado' else 'interrumpido'

    exigir_ia = entrada.get('exigir_ia', True)
    if exigir_ia and not resultado.get('llm_disponible'):
        if resultado.get('timeout_remoto_incierto'):
            estado_final = trabajos.marcar_interrumpido(
                trabajo_id, worker_id, 'timeout_ollama_incierto',
                resultado.get('mensaje') or 'Timeout esperando a Ollama con estado remoto incierto.',
                duracion=duracion,
            )
            logger.info('Trabajo %s marcado como interrumpido (timeout_ollama_incierto).', trabajo_id)
            return 'completado' if estado_final == 'conciliado' else 'interrumpido'
        trabajos.marcar_fallido(
            trabajo_id, worker_id, 'ia_no_disponible',
            resultado.get('mensaje') or 'La IA exigida no devolvió un análisis válido.',
            duracion=duracion,
        )
        logger.info('Trabajo %s marcado como fallido (ia_no_disponible).', trabajo_id)
        return 'fallido'

    if resultado.get('reporte_ia_generado'):
        try:
            evaluacion_id = trabajos.completar_trabajo_atomico(
                trabajo_id, worker_id, resultado, duracion=duracion, procedencia='ollama_experimental'
            )
            logger.info('Trabajo %s completado atómicamente con evaluación %s.', trabajo_id, evaluacion_id)
            return 'completado'
        except Exception as exc:
            logger.warning('Fallo de persistencia del trabajo %s: %s', trabajo_id, type(exc).__name__)
            try:
                estado_final = trabajos.marcar_fallido(
                    trabajo_id, worker_id, 'error_persistencia',
                    'El análisis terminó, pero no pudo persistirse de forma atómica en PostgreSQL.',
                    duracion=duracion,
                )
                return 'completado' if estado_final == 'conciliado' else 'fallido'
            except BaseNoDisponible:
                logger.error('PostgreSQL no disponible al registrar fallo del trabajo %s.', trabajo_id)
                return 'error_conexion'

    # Solo llega aquí si exigir_ia es False y la evaluación cayó a reglas locales.
    try:
        trabajos.completar_trabajo_respaldo(trabajo_id, worker_id, resultado, duracion=duracion)
        logger.info('Trabajo %s completado con reglas locales (exigir_ia=false).', trabajo_id)
        return 'completado'
    except BaseNoDisponible:
        logger.error('No se pudo guardar resultado de respaldo para %s.', trabajo_id)
        return 'error_conexion'


def ejecutar_ciclo(worker_id, *, evaluador=None, recuperar_todos=False):
    _registrar_salud()
    resumen = trabajos.recuperar_trabajos_interrumpidos(todos_en_curso=recuperar_todos, worker_id=worker_id)
    if resumen['conciliados'] or resumen['interrumpidos'] or resumen.get('expirados_cola'):
        logger.info(
            'Recuperación de trabajos: conciliados=%s interrumpidos=%s expirados_cola=%s',
            len(resumen['conciliados']), len(resumen['interrumpidos']), len(resumen.get('expirados_cola', [])),
        )
    with trabajos.exclusion_evaluacion_global() as adquirido:
        if not adquirido:
            # Una evaluación síncrona (POST /api/evaluar o UI) está activa; esperar sin reclamar.
            return None
        trabajo = trabajos.reclamar_siguiente_trabajo(worker_id)
        if not trabajo:
            return None
        logger.info('Trabajo %s reclamado por %s.', trabajo['id'], worker_id)
        return procesar_trabajo(trabajo, worker_id, evaluador=evaluador)


def ejecutar_worker(*, una_vez=False, evaluador=None):
    _configurar_logs()
    validar_entorno_worker()
    cfg = trabajos.configuracion_asincrona()
    worker_id = f"{socket.gethostname()}-{os.getpid()}"
    detener = threading.Event()

    def _manejar_senal(signum, _frame):
        logger.info('Señal %s recibida; deteniendo admisión de nuevos trabajos.', signum)
        detener.set()

    for senal in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(senal, _manejar_senal)
        except ValueError:
            pass

    candado = adquirir_candado_worker()
    ultimo_mantenimiento = 0.0
    try:
        logger.info('Worker de riesgos iniciado (%s, entorno=%s).', worker_id, modo())
        _registrar_salud()
        resumen = trabajos.recuperar_trabajos_interrumpidos(todos_en_curso=True, worker_id=worker_id)
        if resumen['conciliados'] or resumen['interrumpidos'] or resumen.get('expirados_cola'):
            logger.info(
                'Recuperación al arranque: conciliados=%s interrumpidos=%s expirados_cola=%s',
                len(resumen['conciliados']), len(resumen['interrumpidos']), len(resumen.get('expirados_cola', [])),
            )
        while not detener.is_set():
            _registrar_salud()
            try:
                candado.execute('SELECT 1')
            except psycopg.Error:
                logger.error('Se perdió la conexión de candado exclusivo; saliendo para reinicio limpio.')
                return 1
            ahora = time.monotonic()
            if ahora - ultimo_mantenimiento >= 300:
                try:
                    purgados = trabajos.purgar_historial_trabajos()
                    if purgados:
                        logger.info('Historial de trabajos purgado: %s registros terminales antiguos.', purgados)
                except BaseNoDisponible:
                    logger.warning('No se pudo purgar historial en este ciclo.')
                ultimo_mantenimiento = ahora
            try:
                resultado = ejecutar_ciclo(worker_id, evaluador=evaluador, recuperar_todos=False)
            except BaseNoDisponible:
                logger.warning('PostgreSQL temporalmente no disponible; reintentando en siguiente ciclo.')
                resultado = None
            if una_vez:
                return 0
            if resultado is None:
                detener.wait(cfg['poll_segundos'])
        logger.info('Worker de riesgos detenido ordenadamente.')
        return 0
    finally:
        try:
            candado.close()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description='Worker independiente de evaluaciones asíncronas PIMS Riesgos V3.')
    parser.add_argument('--salud', action='store_true', help='Verifica el latido local del worker y sale 0/1.')
    parser.add_argument('--una-vez', action='store_true', help='Procesa a lo sumo un trabajo pendiente y termina.')
    args = parser.parse_args()
    if args.salud:
        raise SystemExit(0 if verificar_salud() else 1)
    raise SystemExit(ejecutar_worker(una_vez=args.una_vez))


if __name__ == '__main__':
    main()
