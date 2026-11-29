"""Embeddings locales mediante Ollama. Instalar modelo con ollama pull embeddinggemma."""
from mantenimiento.metricas import medir
import os
from urllib.parse import urlsplit
import requests


def _validar_url_local(url):
    partes = urlsplit(url)
    if (partes.scheme != "http" or partes.hostname not in {"localhost", "127.0.0.1", "::1"}
            or partes.username or partes.password or partes.path or partes.query or partes.fragment):
        raise ValueError("La URL de embeddings debe apuntar a Ollama local, por ejemplo http://127.0.0.1:11434.")
    return url


def generar_embeddings(textos, consulta=False):
    if not textos:
        return []
    url = _validar_url_local(os.getenv("RAG_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"))
    modelo = os.getenv("RAG_EMBED_MODEL", "embeddinggemma")
    # Prefijos de recuperación documentados por Google para EmbeddingGemma.
    if modelo.split(":")[0] == "embeddinggemma":
        prefijo = "task: search result | query: " if consulta else "title: none | text: "
        textos = [prefijo + texto for texto in textos]
    r = requests.post(
        url + "/api/embed",
        json={"model": modelo, "input": textos},
        timeout=180,
        allow_redirects=False,
        proxies={"http": None, "https": None},
    )
    r.raise_for_status()
    vectors = r.json().get("embeddings", [])
    if len(vectors) != len(textos) or any(not v for v in vectors):
        raise ValueError("Embeddings incompletos.")
    return vectors


@medir('rag.embedding_consulta')
def generar_embedding(texto):
    return generar_embeddings([texto], consulta=True)[0]
