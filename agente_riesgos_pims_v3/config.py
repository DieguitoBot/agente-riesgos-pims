"""Configuración local; carga .env sin reemplazar variables del entorno."""
from contextlib import contextmanager
from contextvars import ContextVar
import math
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit
from db.entorno import modo

_PLAZO_MONOTONIC = ContextVar('pims_plazo_monotonic', default=None)


class TiempoTrabajoExcedido(RuntimeError):
    """Indica vencimiento efectivo del tiempo máximo de ejecución de un trabajo."""

    def __init__(self, mensaje, *, inferencia_iniciada=False):
        super().__init__(mensaje)
        self.inferencia_iniciada = bool(inferencia_iniciada)


@contextmanager
def plazo_ejecucion(segundos):
    limite = time.monotonic() + float(segundos)
    token = _PLAZO_MONOTONIC.set(limite)
    try:
        yield limite
    finally:
        _PLAZO_MONOTONIC.reset(token)


def plazo_vencido():
    limite = _PLAZO_MONOTONIC.get()
    return limite is not None and time.monotonic() >= limite


def timeout_efectivo(nominal, *, inferencia_iniciada=False):
    limite = _PLAZO_MONOTONIC.get()
    if limite is None:
        return float(nominal)
    restante = limite - time.monotonic()
    if restante <= 0.05:
        raise TiempoTrabajoExcedido(
            'El trabajo superó el tiempo máximo permitido.',
            inferencia_iniciada=inferencia_iniciada,
        )
    return min(float(nominal), restante)


def validar_url_ollama(url):
    try:
        partes = urlsplit(url)
        hosts = {'localhost', '127.0.0.1', '::1'} if modo() == 'local' else {'ollama-riesgos'}
        if (partes.scheme != 'http' or partes.hostname not in hosts
                or partes.username is not None or partes.password is not None
                or partes.path or partes.query or partes.fragment
                or '\\' in url or any(ord(c) < 33 for c in url)
                or (partes.port is not None and partes.port < 1)
                or (modo() == 'vps' and partes.port != 11434)):
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError('URL de Ollama no autorizada para este entorno.') from None
    return url


def validar_modelo(modelo):
    if (not isinstance(modelo, str) or len(modelo) > 160
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]*', modelo)
            or modelo.lower().endswith((':cloud', '-cloud')) or '://' in modelo):
        raise ValueError('Modelo local inválido; modelos cloud no autorizados.')
    if modo() == 'vps' and modelo not in {obtener_modelo(), os.getenv('RAG_EMBED_MODEL', 'embeddinggemma')}:
        raise ValueError('Modelo no autorizado en VPS.')
    return modelo

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env", override=False)
except ImportError:
    pass


def obtener_modelo():
    return os.getenv("OLLAMA_MODEL", "qwen3.5:4b-q4_K_M").strip()


def obtener_configuracion(modelo_solicitado=None):
    url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    modelo = obtener_modelo() if modelo_solicitado is None else modelo_solicitado
    if not isinstance(modelo, str) or len(modelo) > 160:
        raise ValueError("Modelo inválido.")
    modelo = modelo.strip()
    try:
        timeout = float(os.getenv("OLLAMA_TIMEOUT", "900"))
    except ValueError as exc:
        raise ValueError("OLLAMA_TIMEOUT debe ser un número positivo de segundos.") from exc
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("OLLAMA_TIMEOUT debe ser un número positivo de segundos.")
    validar_url_ollama(url)
    validar_modelo(modelo)
    if modo() == 'vps' and modelo != obtener_modelo():
        raise ValueError('La evaluación VPS solo admite el modelo generativo configurado.')
    limites = {}
    for variable, defecto in (("OLLAMA_NUM_CTX", 32768), ("OLLAMA_NUM_PREDICT", 5120)):
        try:
            valor = int(os.getenv(variable, str(defecto)))
        except ValueError as exc:
            raise ValueError(f"{variable} debe ser un entero positivo.") from exc
        if valor <= 0:
            raise ValueError(f"{variable} debe ser un entero positivo.")
        limites[variable] = valor
    if limites["OLLAMA_NUM_PREDICT"] >= limites["OLLAMA_NUM_CTX"]:
        raise ValueError("OLLAMA_NUM_CTX debe superar OLLAMA_NUM_PREDICT para reservar espacio a las fuentes.")
    hilos = int(os.getenv('OLLAMA_NUM_THREAD', '4' if modo() == 'vps' else '0'))
    permanencia = os.getenv('OLLAMA_KEEP_ALIVE', '10m')
    if (hilos < 0 or (hilos == 0 and 'OLLAMA_NUM_THREAD' in os.environ)
            or not re.fullmatch(r'(?:0|[1-9][0-9]*[smh])', permanencia)):
        raise ValueError('Hilos o permanencia de Ollama inválidos.')
    think_raw = os.getenv('OLLAMA_THINK', 'auto').strip().lower()
    if think_raw in ('', 'auto'):
        think = None
    elif think_raw in ('false', '0', 'no', 'off'):
        think = False
    elif think_raw in ('true', '1', 'si', 'on'):
        think = True
    else:
        raise ValueError('OLLAMA_THINK debe ser auto, true o false.')
    return {"url": url, "modelo": modelo, "timeout": timeout,
            "num_ctx": limites["OLLAMA_NUM_CTX"], "num_predict": limites["OLLAMA_NUM_PREDICT"],
            "num_thread": hilos or None, "keep_alive": permanencia, "think": think,
            "perfil_inferencia": perfil_inferencia()}


def perfil_inferencia():
    """Devuelve 'estandar' o 'compacto' (validado). En VPS sin variable usa 'estandar' salvo configuración explícita."""
    valor = os.getenv('PIMS_PERFIL_INFERENCIA', 'estandar').strip().lower()
    if valor in ('', 'estandar', 'standard'):
        return 'estandar'
    if valor in ('compacto', 'compact'):
        return 'compacto'
    raise ValueError("PIMS_PERFIL_INFERENCIA debe ser 'estandar' o 'compacto'.")


def _entero_env(nombre, defecto, minimo, maximo):
    bruto = os.getenv(nombre)
    if bruto is None or not bruto.strip():
        return defecto
    try:
        valor = int(bruto)
    except ValueError as exc:
        raise ValueError(f"{nombre} debe ser un entero.") from exc
    if not minimo <= valor <= maximo:
        raise ValueError(f"{nombre} debe estar entre {minimo} y {maximo}.")
    return valor


def limites_contexto():
    """Presupuesto configurable de fragmentos y caracteres por fuente documental."""
    compacto = perfil_inferencia() == 'compacto'
    return {
        'max_iso': _entero_env('PIMS_MAX_FRAGMENTOS_ISO', 5 if compacto else 8, 1, 16),
        'max_chars_iso': _entero_env('PIMS_MAX_CHARS_ISO', 900 if compacto else 1800, 300, 4000),
        'max_ley': _entero_env('PIMS_MAX_FRAGMENTOS_LEY', 5 if compacto else 8, 1, 16),
        'max_chars_ley': _entero_env('PIMS_MAX_CHARS_LEY', 900 if compacto else 1800, 300, 4000),
        'max_rag': _entero_env('PIMS_MAX_FRAGMENTOS_RAG', 6 if compacto else 12, 1, 20),
        'max_chars_rag': _entero_env('PIMS_MAX_CHARS_RAG', 900 if compacto else 0, 0, 4000),
        'max_citas_por_fuente': _entero_env('PIMS_MAX_CITAS_POR_FUENTE', 5 if compacto else 20, 1, 40),
    }
