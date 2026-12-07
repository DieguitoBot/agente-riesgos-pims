"""Autenticación global del servicio interno. No almacena credenciales en navegador."""
from functools import wraps
from hmac import compare_digest
import os
import threading
from uuid import UUID
from urllib.parse import urlsplit

from flask import g, jsonify, request
from db.entorno import modo, secreto, validar_dsn


PERMISOS_VPS = {
    'servicio': frozenset({
        'evaluaciones:crear',
        'evaluaciones:leer',
        'reportes:leer',
        'planes:leer',
        'trabajos:propios',
        'documentos:leer',
    }),
    'ui': frozenset({
        'evaluaciones:crear',
        'evaluaciones:leer',
        'reportes:leer',
        'planes:leer',
        'planes:escribir',
        'trabajos:propios',
        'documentos:leer',
    }),
}


def requiere_permiso_vps(permiso):
    """Aplica privilegios mínimos por tipo de identidad en VPS; conserva modo local intacto."""
    def decorador(vista):
        @wraps(vista)
        def ejecutar(*args, **kwargs):
            if modo() != 'vps':
                return vista(*args, **kwargs)
            rol = getattr(g, 'rol_vps', '')
            if permiso not in PERMISOS_VPS.get(rol, ()):
                return jsonify(
                    error='La identidad autorizada no tiene permiso para esta operación.',
                    codigo='permiso_insuficiente',
                ), 403
            return vista(*args, **kwargs)
        return ejecutar
    return decorador


def _igual(a, b):
    return bool(b) and compare_digest(a.encode('utf-8'), b.encode('utf-8'))


def instalar(app):
    if modo() != 'vps':
        return
    if len(secreto('PIMS_SERVICE_TOKEN')) < 32:
        raise ValueError('Configura un token de servicio VPS de al menos 32 caracteres.')
    if secreto('PIMS_DATABASE_ADMIN_URL'):
        raise ValueError('El proceso web VPS no admite credenciales de mantenimiento.')
    validar_dsn(secreto('PIMS_DATABASE_URL'))
    origen_ui = os.getenv('PIMS_UI_ORIGIN', '').rstrip('/')
    if origen_ui:
        partes = urlsplit(origen_ui)
        if (partes.scheme != 'https' or not partes.hostname or partes.username is not None
                or partes.password is not None or partes.path or partes.query or partes.fragment
                or '\\' in origen_ui or any(ord(c)<33 for c in origen_ui)):
            raise ValueError('PIMS_UI_ORIGIN debe ser el origen HTTPS autorizado de la interfaz.')
        _ = partes.port

    @app.before_request
    def autenticar():
        if request.path == '/health/live' and request.method in ('GET', 'HEAD'):
            return None
        # Rechazar envíos desde otros sitios, incluso con credenciales Basic recordadas.
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            if (request.headers.get('Sec-Fetch-Site') == 'cross-site'
                    or (request.headers.get('Origin') and request.headers['Origin'] != (origen_ui or request.host_url.rstrip('/')))):
                return jsonify(error='Origen no autorizado.'), 403
        servicio = _igual(request.headers.get('Authorization', ''), 'Bearer ' + secreto('PIMS_SERVICE_TOKEN'))
        auth = request.authorization
        usuario, clave = secreto('PIMS_UI_USER'), secreto('PIMS_UI_PASSWORD')
        interfaz = bool(auth and auth.type == 'basic' and len(clave) >= 32
                        and _igual(auth.username or '', usuario) and _igual(auth.password or '', clave))
        if not (servicio or interfaz):
            return jsonify(error='Autenticación requerida.'), 401, {'WWW-Authenticate': 'Basic realm="PIMS Riesgos", charset="UTF-8"'}
        g.acceso_vps = True
        g.rol_vps = 'servicio' if servicio else 'ui'
        g.actor = 'servicio:orquestador' if servicio else f'ui:{usuario}'
        g.trazabilidad = {}
        for cabecera,campo in (('X-Request-ID','request_id'),('X-Correlation-ID','correlation_id'),('X-Execution-ID','execution_id')):
            valor = request.headers.get(cabecera)
            if valor:
                try:
                    g.trazabilidad[campo] = str(UUID(valor))
                except (ValueError, AttributeError):
                    return jsonify(error='Identificador de trazabilidad inválido.'), 400

    @app.after_request
    def privado(respuesta):
        respuesta.headers['Cache-Control'] = 'no-store, private'
        respuesta.headers['X-Content-Type-Options'] = 'nosniff'
        respuesta.headers['Referrer-Policy'] = 'no-referrer'
        return respuesta


_lock = threading.Lock()
_limite = None


def _adquirir_exclusion_compartida():
    from trabajos import exclusion_evaluacion_global
    return exclusion_evaluacion_global(verificar_trabajo_en_curso=True)


def limitar_evaluacion(vista):
    @wraps(vista)
    def ejecutar(*args, **kwargs):
        global _limite
        if modo() != 'vps':
            return vista(*args, **kwargs)
        with _lock:
            if _limite is None:
                cantidad = int(os.getenv('PIMS_EVALUACIONES_SIMULTANEAS', '1'))
                if cantidad < 1:
                    raise ValueError('Concurrencia inválida.')
                _limite = threading.BoundedSemaphore(cantidad)
        if not _limite.acquire(blocking=False):
            return jsonify(error='Hay una evaluación en curso.'), 429, {'Retry-After': '30'}
        try:
            from db.repositorio import BaseNoDisponible
            try:
                with _adquirir_exclusion_compartida() as adquirido:
                    if not adquirido:
                        return jsonify(error='Hay una evaluación en curso.'), 429, {'Retry-After': '30'}
                    return vista(*args, **kwargs)
            except BaseNoDisponible:
                return jsonify(error='No se pudo verificar la exclusión global de evaluaciones en PostgreSQL.'), 503
        finally:
            _limite.release()
    return ejecutar
