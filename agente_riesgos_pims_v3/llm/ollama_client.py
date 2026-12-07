"""Cliente HTTP de Ollama. No instala, descarga ni ejecuta modelos."""
from mantenimiento.metricas import medir
import json
import logging

import requests

from config import (
    TiempoTrabajoExcedido,
    obtener_configuracion,
    obtener_modelo,
    plazo_vencido,
    timeout_efectivo,
)
from knowledge.normalizacion import colapsar_espacios, evidencia_en_descripcion
from prompts.riesgo_prompt import (
    ESQUEMA_ANALISIS,
    construir_esquema,
    construir_esquema_compacto,
    construir_mensajes,
    construir_mensajes_compactos,
    construir_paquete_compacto,
    hidratar_analisis_compacto,
)

logger = logging.getLogger(__name__)
logger.addHandler(logging.NullHandler())


class OllamaError(Exception):
    """Fallo controlado que permite activar las reglas locales."""


class OllamaTransporteError(OllamaError):
    """Fallo de transporte o HTTP hacia Ollama; nunca se reintenta automáticamente."""


class OllamaTimeoutError(OllamaTransporteError):
    """Timeout local esperando a Ollama con estado remoto incierto; nunca se reintenta."""


class OllamaFormatoError(OllamaError):
    """Respuesta recibida con JSON, esquema, evidencia o citas inválidas; admite 1 reparación."""


def _configuracion(modelo=None):
    try:
        return obtener_configuracion(modelo)
    except ValueError as exc:
        raise OllamaError(str(exc)) from exc


@medir('ollama.http')
def _solicitar(metodo, ruta, config, **kwargs):
    timeout_base = config["timeout"] if metodo == "POST" else min(3, config["timeout"])
    timeout_ef = timeout_efectivo(timeout_base, inferencia_iniciada=False) if metodo == "POST" else timeout_base
    try:
        with requests.Session() as session:
            # El servicio local no utiliza proxies ni credenciales del entorno.
            session.trust_env = False
            response = session.request(
                metodo, config["url"] + ruta,
                timeout=(min(3, timeout_ef), timeout_ef),
                allow_redirects=False, **kwargs,
            )
            if response.status_code == 404 and metodo == "POST":
                raise OllamaTransporteError(
                    f"El modelo {config['modelo']} no está instalado o la ruta de Ollama no existe. "
                    f"Comprueba ollama list; instala manualmente con: ollama pull {config['modelo']}."
                )
            if not 200 <= response.status_code < 300:
                raise OllamaTransporteError(f"Ollama devolvió un error HTTP {response.status_code}.")
            return response.json()
    except requests.Timeout as exc:
        if metodo == "POST" and plazo_vencido():
            raise TiempoTrabajoExcedido(
                "El trabajo superó el tiempo máximo permitido durante la inferencia en Ollama; "
                "se cerró la espera local sin garantía de cancelación remota.",
                inferencia_iniciada=True,
            ) from exc
        raise OllamaTimeoutError(
            f"Ollama no completó la respuesta en {config['timeout']:g} segundos. "
            "La inferencia remota pudo continuar; no se reintenta automáticamente. "
            "Revisa la carga del equipo o aumenta OLLAMA_TIMEOUT."
        ) from exc
    except requests.ConnectionError as exc:
        raise OllamaTransporteError("No se pudo conectar con Ollama local. Comprueba el servicio (ollama serve), la URL y los permisos de conexión.") from exc
    except (requests.RequestException, ValueError) as exc:
        raise OllamaTransporteError("No se pudo obtener una respuesta JSON válida del servicio Ollama.") from exc


def _validar_campo(valor, esquema, ruta):
    """Valida el subconjunto JSON Schema del contrato sin dependencias nuevas."""
    tipo = esquema['type']
    if isinstance(tipo, list):
        if valor is None and 'null' in tipo:
            return None
        tipo = next(t for t in tipo if t != 'null')
    if tipo == 'object':
        if not isinstance(valor, dict) or any(k not in valor for k in esquema['required']):
            raise OllamaFormatoError(f'Ollama devolvió campos incompletos en {ruta}.')
        return {k: _validar_campo(valor[k], sub, ruta + '.' + k)
                for k, sub in esquema['properties'].items() if k in valor}
    if tipo == 'array':
        if not isinstance(valor, list) or ('maxItems' in esquema and len(valor) > esquema['maxItems']):
            raise OllamaFormatoError(f'Ollama devolvió una lista inválida en {ruta}.')
        return [_validar_campo(v, esquema['items'], ruta) for v in valor]
    if tipo == 'integer':
        if type(valor) is not int or not esquema['minimum'] <= valor <= esquema['maximum']:
            raise OllamaFormatoError(f'Ollama devolvió una cifra inválida en {ruta}.')
        return valor
    if tipo == 'string':
        if not isinstance(valor, str) or not valor.strip():
            raise OllamaFormatoError(f'Ollama devolvió texto inválido en {ruta}.')
        valor = valor.strip()
        if 'enum' in esquema and valor not in esquema['enum']:
            raise OllamaFormatoError(f'Ollama devolvió una opción inválida en {ruta}.')
        return valor
    raise OllamaFormatoError('Tipo de análisis no admitido.')


def validar_analisis(datos):
    # Compatibilidad con respuestas anteriores sin referencias RAG.
    esquema = dict(ESQUEMA_ANALISIS, required=[k for k in ESQUEMA_ANALISIS['required'] if k != 'referencias_rag'])
    resultado = _validar_campo(datos, esquema, 'análisis')
    opinion = resultado['opinion_llm']
    if (opinion['probabilidad'] is None) != (opinion['impacto'] is None):
        raise OllamaFormatoError('La valoración IA debe incluir ambas cifras o ambas nulas.')
    return resultado


def _extraer_json_objeto(texto):
    if not isinstance(texto, str):
        raise OllamaFormatoError("Ollama no devolvió contenido de texto.")
    try:
        return json.loads(texto)
    except ValueError:
        inicio = texto.find("{")
        if inicio < 0:
            raise OllamaFormatoError("Ollama no devolvió un JSON recuperable.")
        try:
            datos, _ = json.JSONDecoder().raw_decode(texto[inicio:])
            return datos
        except ValueError as exc:
            raise OllamaFormatoError("Ollama devolvió JSON inválido. Se requiere repetir el análisis.") from exc


def recuperar_analisis(texto):
    """Recupera JSON puro, cercado o rodeado de texto; nunca ejecuta contenido."""
    return validar_analisis(_extraer_json_objeto(texto))


def recuperar_analisis_compacto(texto, paquete):
    """Recupera JSON compacto, hidrata determinísticamente hechos/citas/resúmenes y valida contrato completo."""
    datos_brutos = _extraer_json_objeto(texto)
    try:
        hidratado = hidratar_analisis_compacto(datos_brutos, paquete)
    except ValueError as exc:
        raise OllamaFormatoError(f"Respuesta compacta inválida: {exc}") from exc
    return validar_analisis(hidratado)


@medir('validacion.vinculos')
def validar_vinculos_documentales(analisis, contexto):
    """Pide reparación antes de que el reporte pierda citas inválidas al filtrarse."""
    riesgos = {r['riesgo'] for r in analisis['riesgos_identificados']}
    descripcion = contexto.get('descripcion', '')
    minimo_ev = max(1, min(8, len(colapsar_espacios(descripcion))))
    for campo, origen, identificador, clave, cita_campo, maximo in (
            ('referencias_rag', 'contexto_rag', 'fuente_id', 'id', 'cita', 240),
            ('referencias_ley', 'contexto_legal', 'articulo', 'articulo', 'cita_normativa', 160),
            ('referencias_iso', 'contexto_documental', 'control', 'control', 'cita_normativa', 160)):
        fuentes = {f[clave]: f for f in contexto.get(origen, {}).get('fragmentos', [])}
        for ref in analisis.get(campo, []):
            fuente = fuentes.get(ref[identificador])
            cita = colapsar_espacios(ref[cita_campo])
            motivo = None
            if not fuente:
                motivo = 'fuente no recuperada'
            elif not 20 <= len(cita) <= maximo or cita not in colapsar_espacios(fuente['texto']):
                motivo = 'la cita no pertenece a la fuente o tiene una longitud inválida'
            elif ref['riesgo'] not in riesgos:
                motivo = 'el nombre del riesgo no coincide con los riesgos identificados'
            elif not evidencia_en_descripcion(ref['evidencia'], descripcion, minimo=minimo_ev):
                motivo = 'la evidencia no es literal del escenario'
            if motivo:
                raise OllamaFormatoError(f"Referencia inválida en {campo}: {ref[identificador]}. "
                                         f"Motivo: {motivo}. "
                                         "Selecciona una cita literal de ESA fuente y usa el nombre exacto "
                                         "del riesgo y evidencia literal del escenario; omítela si no aplica.")


@medir('ollama.total')
def analizar_con_ollama(contexto):
    config = _configuracion(contexto.get('modelo_solicitado'))
    usar_compacto = config.get('perfil_inferencia') == 'compacto'
    paquete = construir_paquete_compacto(contexto) if usar_compacto else None
    esquema_base = construir_esquema_compacto(paquete) if usar_compacto else construir_esquema(contexto)
    mensajes_base = construir_mensajes_compactos(contexto, paquete) if usar_compacto else construir_mensajes(contexto)
    mensajes = list(mensajes_base)
    # Repetir solo errores de formato; un timeout no provoca otra espera completa.
    for intento in range(2):
        timeout_efectivo(config['timeout'], inferencia_iniciada=(intento > 0))
        logger.info('Generando análisis con %s (perfil=%s, intento %s/2).',
                    config['modelo'], config.get('perfil_inferencia', 'estandar'), intento + 1)
        solicitud = {
            "model": config["modelo"], "messages": mensajes,
            "stream": False, "format": esquema_base,
            "options": {"temperature": 0, "num_predict": config["num_predict"], "num_ctx": config["num_ctx"]},
            "keep_alive": config["keep_alive"],
        }
        if config['num_thread'] is not None:
            solicitud['options']['num_thread'] = config['num_thread']
        if config['modelo'].split(':')[0] in ('qwen3', 'qwen3.5'):
            # Configurable vía OLLAMA_THINK (auto mantiene think=False en Qwen3/3.5 para no agotar el presupuesto JSON).
            razonar = False if config.get('think') is None else bool(config['think'])
            solicitud['think'] = razonar
            if not razonar:
                solicitud['options'].update(temperature=0.2, presence_penalty=0)
        elif config.get('think') is not None:
            solicitud['think'] = bool(config['think'])
        respuesta = _solicitar("POST", "/api/chat", config, json=solicitud)
        try:
            if not isinstance(respuesta, dict) or respuesta.get("done") is False:
                raise OllamaFormatoError("Ollama devolvió una respuesta incompleta.")
            if respuesta.get("done_reason") == "length":
                raise OllamaFormatoError("Ollama alcanzó el límite de generación sin completar el análisis.")
            mensaje = respuesta.get("message")
            if not isinstance(mensaje, dict):
                raise OllamaFormatoError("Ollama devolvió una respuesta sin mensaje válido.")
            analisis = (
                recuperar_analisis_compacto(mensaje.get("content"), paquete)
                if usar_compacto
                else recuperar_analisis(mensaje.get("content"))
            )
            descripcion = contexto.get("descripcion", "")
            minimo_ev = max(1, min(8, len(colapsar_espacios(descripcion))))
            for riesgo in analisis['riesgos_identificados']:
                if not evidencia_en_descripcion(riesgo['evidencia'], descripcion, minimo=minimo_ev):
                    raise OllamaFormatoError("Un riesgo contiene evidencia que no aparece literalmente en el escenario: "
                                             + json.dumps(riesgo['evidencia'], ensure_ascii=False)
                                             + ". Copia un tramo continuo del escenario, sin resumirlo ni añadir palabras.")
            validar_vinculos_documentales(analisis, contexto)
            return analisis
        except OllamaFormatoError as exc:
            logger.warning('El intento %s no superó la validación de formato: %s', intento + 1, exc)
            if intento:
                raise OllamaFormatoError(f"No se obtuvo un análisis válido tras dos intentos: {exc}") from exc
            # Reparar el contrato conservando las fuentes; nunca reintentar transporte ni timeout.
            mensajes = list(mensajes_base) + [{
                'role': 'user',
                'content': "Repite el análisis detallado. El intento anterior falló: " + str(exc)
                    + " Usa evidencia literal del escenario, todos los campos del contrato y listas vacías"
                    + " cuando no haya sustento. Mantén las fuentes anteriores. Evita repeticiones."
            }]


def _modelos_cargados_ollama(config):
    """Consulta modelos actualmente cargados en RAM (/api/ps) sin afectar el estado si falla."""
    try:
        datos = _solicitar("GET", "/api/ps", config)
    except OllamaError:
        return []
    if not isinstance(datos, dict) or not isinstance(datos.get("models"), list):
        return []
    return sorted({
        x.get("name") or x.get("model")
        for x in datos["models"]
        if isinstance(x, dict) and isinstance(x.get("name") or x.get("model"), str)
    })


def consultar_estado():
    """Comprueba servicio, modelos instalados y modelos cargados en RAM; no carga modelos."""
    modelo = obtener_modelo()
    try:
        config = _configuracion()
        datos = _solicitar("GET", "/api/tags", config)
        if not isinstance(datos, dict) or not isinstance(datos.get("models"), list):
            raise OllamaError("Ollama devolvió una lista de modelos inválida.")
        nombre = modelo if ":" in modelo.rsplit("/", 1)[-1] else modelo + ":latest"
        instalado = any(isinstance(x, dict) and nombre in (x.get("name"), x.get("model")) for x in datos["models"])
        modelos = sorted({x.get("name") or x.get("model") for x in datos["models"]
                          if isinstance(x, dict) and isinstance(x.get("name") or x.get("model"), str)})
        cargados = _modelos_cargados_ollama(config)
        cargado = nombre in cargados or modelo in cargados
        if instalado and cargado:
            mensaje = "Ollama conectado; modelo disponible y cargado actualmente en memoria."
        elif instalado:
            mensaje = "Ollama conectado; modelo disponible para inferencia (en reposo fuera de memoria; se cargará al evaluar)."
        else:
            mensaje = f"Ollama conectado, pero el modelo no está instalado. Ejecuta manualmente: ollama pull {modelo}."
        return {
            "ollama": instalado,
            "ollama_conectado": True,
            "modelo_disponible": instalado,
            "modelo_cargado": cargado,
            "modelos_cargados": cargados,
            "servicio_disponible": True,
            "modelo": modelo,
            "skill": "evaluar_riesgo",
            "mensaje": mensaje,
            "modelos_instalados": modelos,
            "timeout_segundos": config["timeout"],
            "perfil_inferencia": config.get("perfil_inferencia", "estandar"),
            "think_configurado": "auto" if config["think"] is None else ("true" if config["think"] else "false"),
        }
    except OllamaError as exc:
        return {
            "ollama": False,
            "ollama_conectado": False,
            "modelo_disponible": False,
            "modelo_cargado": False,
            "modelos_cargados": [],
            "servicio_disponible": False,
            "modelo": modelo,
            "skill": "evaluar_riesgo",
            "mensaje": str(exc),
        }
