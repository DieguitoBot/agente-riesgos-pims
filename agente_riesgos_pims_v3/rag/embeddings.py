"""Embeddings locales mediante Ollama. Instalar modelo con ollama pull embeddinggemma."""
from mantenimiento.metricas import medir
import os
import math
from urllib.parse import urlsplit
import requests
from db.entorno import modo


def _validar_url_local(url):
    from config import validar_url_ollama
    return validar_url_ollama(url)


def generar_embeddings(textos, consulta=False):
    if not textos:
        return []
    url = _validar_url_local(os.getenv("RAG_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"))
    modelo = os.getenv("RAG_EMBED_MODEL", "embeddinggemma")
    from config import validar_modelo
    validar_modelo(modelo)
    # Prefijos de recuperación documentados por Google para EmbeddingGemma.
    if modelo.split(":")[0] == "embeddinggemma":
        prefijo = "task: search result | query: " if consulta else "title: none | text: "
        textos = [prefijo + texto for texto in textos]
    timeout=float(os.getenv('RAG_EMBED_TIMEOUT', '180'))
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Timeout de embeddings inválido.')
    solicitud={"model":modelo,"input":textos}
    if modo() == 'vps' or 'OLLAMA_EMBED_KEEP_ALIVE' in os.environ:
        from re import fullmatch
        permanencia=os.getenv('OLLAMA_EMBED_KEEP_ALIVE', '0')
        if not fullmatch(r'(?:0|[1-9][0-9]*[smh])',permanencia):
            raise ValueError('Permanencia de embeddings inválida.')
        solicitud['keep_alive']=permanencia
    from config import TiempoTrabajoExcedido, plazo_vencido, timeout_efectivo
    timeout_ef = timeout_efectivo(timeout, inferencia_iniciada=False)
    try:
        with requests.Session() as session:
            session.trust_env = False
            r = session.post(
                url + "/api/embed",
                json=solicitud,
                timeout=(min(3, timeout_ef), timeout_ef),
                allow_redirects=False,
            )
    except requests.Timeout as exc:
        if plazo_vencido():
            raise TiempoTrabajoExcedido(
                'El trabajo superó el tiempo máximo permitido durante la generación de embeddings.',
                inferencia_iniciada=False,
            ) from exc
        raise
    r.raise_for_status()
    vectors = r.json().get("embeddings", [])
    if len(vectors) != len(textos) or any(not v for v in vectors):
        raise ValueError("Embeddings incompletos.")
    return vectors


@medir('rag.embedding_consulta')
def generar_embedding(texto):
    return generar_embeddings([texto], consulta=True)[0]
