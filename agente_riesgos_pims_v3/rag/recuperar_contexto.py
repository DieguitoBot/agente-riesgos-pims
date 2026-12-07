"""Recuperación híbrida: semántica y términos, con contexto y diversidad de fuentes."""
from mantenimiento.metricas import medir
from collections import Counter
import math
import os
import re
import unicodedata

from requests import RequestException
from rag.embeddings import generar_embedding

VACIAS = set("una uno unos unas los las del para por con sin que como esta este estos estas sus sobre entre desde hasta mediante tiene son fue hay ser se de la el en y o a al un es su no lo mas universidad estudiantes datos".split())
TEMAS = [
    (("acceso", "permis", "autentic", "cuenta", "public", "comparte", "compartid"),
     "seguridad confidencialidad acceso autorizado divulgación datos personales"),
    (("conserv", "indefinid", "elimina", "retencion"),
     "conservación finalidad proporcionalidad supresión datos personales"),
    (("consent", "autoriza", "finalidad"),
     "consentimiento finalidad información titular datos personales"),
    (("copia", "respaldo", "perdida"),
     "disponibilidad respaldo recuperación seguridad información"),
]


def normalizar(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def terminos(texto):
    texto = normalizar(texto)
    identificadores = re.findall(r'\b(?:pims-rie-\d{2}[ab]?|(?:tra|act|rie|acc)-\d{3})\b', texto)
    return identificadores + [t[:7] for t in re.findall(r"[a-z]+", texto) if len(t) > 2 and t not in VACIAS]


def ampliar_consulta(consulta):
    texto = normalizar(consulta)
    temas = [expansion for claves, expansion in TEMAS if any(c in texto for c in claves)]
    return consulta + "\nAspectos de privacidad a contrastar: " + "; ".join(temas) if temas else consulta


def puntajes_lexicos(consulta, fragmentos):
    """BM25 pequeño, calculado sobre el corpus local; no es una confianza."""
    documentos = [Counter(terminos(f["texto"])) for f in fragmentos]
    n = len(documentos)
    media = sum(sum(d.values()) for d in documentos) / max(n, 1) or 1
    palabras = set(terminos(consulta))
    frecuencias = {t: sum(t in d for d in documentos) for t in palabras}
    salida = []
    for documento in documentos:
        longitud = sum(documento.values())
        valor = 0
        for t in palabras:
            tf = documento[t]
            if tf:
                idf = math.log(1 + (n - frecuencias[t] + .5) / (frecuencias[t] + .5))
                valor += idf * tf * 2.2 / (tf + 1.2 * (.25 + .75 * longitud / media))
        salida.append(valor)
    return salida


def filtrar_alcance_pims(consulta, fragmentos):
    """Evita mezclar filas de otros casos cuando el usuario declara IDs explícitos.

    Las relaciones TRA/RIE/ACT se toman de las filas reales de la matriz, nunca
    se deducen por coincidencia de sufijos ni se transfieren al escenario como hechos.
    """
    tratamientos = set(re.findall(r'\bTRA-\d{3}\b', consulta.upper()))
    riesgos = set(re.findall(r'\bRIE-\d{3}\b', consulta.upper()))
    activos = set(re.findall(r'\bACT-\d{3}\b', consulta.upper()))
    for f in fragmentos:
        if f.get('codigo_documental') == 'PIMS-RIE-02':
            for rie, tra, act in re.findall(r'\b(RIE-\d{3})\s*\|\s*(TRA-\d{3})\s*\|\s*(ACT-\d{3})\b', f['texto']):
                if tra in tratamientos:
                    riesgos.add(rie)
                    activos.add(act)
    def compatible(f):
        if not f.get('codigo_documental'):
            return True
        for prefijo, permitidos in (('TRA', tratamientos), ('RIE', riesgos), ('ACT', activos)):
            declarados = set(re.findall(r'\b'+prefijo+r'-\d{3}\b', f['texto']))
            if permitidos and declarados and not permitidos.intersection(declarados):
                return False
        return True
    return [f for f in fragmentos if compatible(f)]


@medir('rag.seleccion')
def seleccionar(consulta, fragmentos, semanticos, k, incluir_metodologia=False):
    if k <= 0:
        return []
    fragmentos = filtrar_alcance_pims(consulta, fragmentos)
    lexicos = puntajes_lexicos(consulta, fragmentos)
    def clave(f):
        return (f["archivo"], f["pagina"], f["fragmento"])
    indices = {clave(f): i for i, f in enumerate(fragmentos)}
    rangos_sem, similitudes = {}, {}
    for rango, f in enumerate(semanticos, 1):
        i = indices.get(clave(f))
        if i is None or fragmentos[i]['texto'] != f['texto']:
            continue  # Una migración concurrente pudo cambiar el corpus.
        rangos_sem[i] = rango
        similitudes[i] = f["similitud"]
    orden_lex = sorted(range(len(fragmentos)), key=lambda i: lexicos[i], reverse=True)
    rangos_lex = {i: rango for rango, i in enumerate(orden_lex[:30], 1) if lexicos[i] > 0}
    candidatos = set(rangos_sem) | set(rangos_lex)
    puntos = {i: (1 / (20 + rangos_sem[i]) if i in rangos_sem else 0)
                  + (1 / (20 + rangos_lex[i]) if i in rangos_lex else 0)
              for i in candidatos}
    orden = sorted(candidatos, key=lambda i: (-puntos[i], i))
    metodologias = [i for i, f in enumerate(fragmentos)
                   if incluir_metodologia and f.get('codigo_documental') == 'PIMS-RIE-01'
                   and f.get('seccion', '').startswith('4.') and '1–5 Bajo' in f['texto']]
    # La evaluación siempre necesita los criterios adoptados, aunque el escenario no diga «metodología».
    fijado = max(metodologias, key=lambda i: len(fragmentos[i]['texto'])) if metodologias else None
    normativo = next((i for i,f in enumerate(fragmentos) if incluir_metodologia and f.get('tipo_fuente')=='iso' and f.get('seccion')=='6.1.3'),None)
    fijos = [i for i in (fijado,normativo) if i is not None]
    if fijos:
        orden = fijos + [i for i in orden if i not in fijos]
    elegidos, archivos = [], Counter()
    for i in orden:
        f = fragmentos[i]
        minimo = 20 if f.get('codigo_documental') else 180
        if len(f["texto"]) < minimo or archivos[f["archivo"]] >= 2:
            continue
        # No completar la cuota con títulos o resultados sin señal suficiente.
        if i not in fijos and lexicos[i] < 1 and similitudes.get(i, 0) < .45:
            continue
        palabras = set(terminos(f["texto"]))
        if any(len(palabras & prev) / max(1, len(palabras | prev)) > .8 for _, prev in elegidos):
            continue
        elegidos.append((i, palabras))
        archivos[f["archivo"]] += 1
        if len(elegidos) == k:
            break
    return [dict(fragmentos[i], id=f"F{n}", similitud=similitudes.get(i),
                 metodo="semántica + términos", relevancia=round(puntos.get(i, 0), 4),
                 seleccion='criterios metodológicos' if i == fijado else 'tratamiento normativo' if i == normativo else 'relevancia temática')
            for n, (i, _) in enumerate(elegidos, 1)]


@medir('rag.total')
def recuperar_contexto_rag(consulta, k=None, incluir_metodologia=False):
    from config import limites_contexto
    from db import repositorio
    from db.repositorio import BaseNoDisponible
    if k is None:
        k = limites_contexto()['max_rag']
    try:
        semantica_activa = os.getenv('PIMS_BUSQUEDA_SEMANTICA', '1') == '1'
        modelo_embed = os.getenv('RAG_EMBED_MODEL', 'embeddinggemma')
        # Evitar doble escaneo SQL en producción sin romper mocks unitarios de leer_fragmentos/leer_vectores.
        usar_consulta_unica = (
            semantica_activa
            and type(repositorio.leer_fragmentos).__name__ == 'function'
            and type(repositorio.leer_vectores).__name__ == 'function'
            and getattr(repositorio.leer_fragmentos, '__module__', '') == 'db.repositorio'
            and getattr(repositorio.leer_vectores, '__module__', '') == 'db.repositorio'
        )
        if usar_consulta_unica:
            fragmentos, vectores = repositorio.leer_fragmentos_con_vectores(modelo_embed)
        else:
            fragmentos = repositorio.leer_fragmentos()
            vectores = repositorio.leer_vectores(modelo_embed) if semantica_activa else []
        semanticos = []
        metodo = 'términos BM25 sobre PostgreSQL'
        if semantica_activa and vectores:
            try:
                consulta_vector = generar_embedding(ampliar_consulta(consulta))
                norma = math.sqrt(sum(v*v for v in consulta_vector))
                if not norma or not math.isfinite(norma):
                    raise ValueError('Vector de consulta inválido')
                largo_q = len(consulta_vector)
                for fuente, vector in vectores:
                    if len(vector) != largo_q:
                        continue
                    denominador = norma * math.sqrt(sum(v*v for v in vector))
                    if denominador and math.isfinite(denominador):
                        score = sum(a*b for a,b in zip(consulta_vector, vector))/denominador
                        semanticos.append(dict(fuente, similitud=round(score, 4)))
                semanticos.sort(key=lambda f: f['similitud'], reverse=True)
                semanticos = semanticos[:30]
                if semanticos:
                    metodo = 'semántica + términos sobre PostgreSQL'
            except (RequestException, OSError, ValueError, RuntimeError) as exc:
                from config import TiempoTrabajoExcedido
                if isinstance(exc, TiempoTrabajoExcedido):
                    raise
                metodo = 'términos BM25 sobre PostgreSQL (embeddings no disponibles)'
        datos = seleccionar(consulta, fragmentos, semanticos, k, incluir_metodologia)
        for dato in datos:
            dato['metodo'] = metodo
    except BaseNoDisponible:
        return dict(estado='base_no_disponible', fragmentos=[],
                    mensaje='No se pudo consultar PostgreSQL. Configura y migra la base del agente.')
    return dict(estado='recuperado' if datos else 'sin_coincidencias', fragmentos=datos,
                mensaje=metodo + '; verificar fuente, vigencia y aplicabilidad.')
