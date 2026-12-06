"""Comparación reproducible de embeddings entre Ollama local (0.35.0) y VPS (0.40.21).

Utiliza exactamente rag.embeddings.generar_embeddings (mismos prefijos y preprocesamiento
del agente). Nunca reindexa ni modifica PostgreSQL.
"""
import argparse
import json
import math
import os
from pathlib import Path
import time
import requests

from config import validar_url_ollama
from rag.embeddings import generar_embeddings

DOCUMENTOS_SONDA = [
    'Control de acceso basado en roles para expedientes académicos de matrícula y revisión periódica de privilegios.',
    'Cifrado en tránsito y confidencialidad de fichas socioeconómicas y datos sensibles de salud estudiantil.',
    'Plazos documentados de conservación, retención y eliminación o anonimización de historiales de biblioteca.',
    'Acuerdo de encargado del tratamiento con proveedor externo, respaldos verificados y segregación de cuentas.',
    'Procedimiento de respuesta ante brechas y publicación accidental de listados personales en enlaces públicos.',
]

CONSULTAS_SONDA = [
    'permisos excesivos y acceso no autorizado a expedientes de matrícula',
    'envío de datos de salud estudiantil sin cifrado por correo personal',
    'conservación indefinida de registros de biblioteca sin plazo de eliminación',
]


def _coseno(a, b):
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if not na or not nb:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def _distancia_l2(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _info_ollama():
    url = validar_url_ollama(os.getenv('RAG_OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/'))
    modelo = os.getenv('RAG_EMBED_MODEL', 'embeddinggemma')
    info = {'modelo': modelo, 'version_ollama': None, 'digest': None}
    with requests.Session() as s:
        s.trust_env = False
        r_ver = s.get(url + '/api/version', timeout=5, allow_redirects=False)
        if r_ver.ok:
            info['version_ollama'] = r_ver.json().get('version')
        r_tags = s.get(url + '/api/tags', timeout=5, allow_redirects=False)
        if r_tags.ok:
            nombre = modelo if ':' in modelo.rsplit('/', 1)[-1] else modelo + ':latest'
            for item in r_tags.json().get('models', []):
                if nombre in (item.get('name'), item.get('model')):
                    info['digest'] = item.get('digest')
                    break
    return info


def exportar_sonda(salida_path):
    info = _info_ollama()
    t0 = time.perf_counter()
    vecs_docs = generar_embeddings(list(DOCUMENTOS_SONDA), consulta=False)
    t_docs = round(time.perf_counter() - t0, 3)
    t1 = time.perf_counter()
    vecs_q = generar_embeddings(list(CONSULTAS_SONDA), consulta=True)
    t_q = round(time.perf_counter() - t1, 3)
    datos = {
        'info': info,
        'dimension': len(vecs_docs[0]) if vecs_docs else 0,
        'duracion_docs_s': t_docs,
        'duracion_consultas_s': t_q,
        'documentos': DOCUMENTOS_SONDA,
        'consultas': CONSULTAS_SONDA,
        'vectores_documentos': vecs_docs,
        'vectores_consultas': vecs_q,
    }
    Path(salida_path).write_text(json.dumps(datos, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'exportado': salida_path, 'info': info, 'dimension': datos['dimension'],
                      'duracion_docs_s': t_docs, 'duracion_consultas_s': t_q}, ensure_ascii=False))


def comparar_sondas(ref_path, obj_path):
    ref = json.loads(Path(ref_path).read_text(encoding='utf-8'))
    obj = json.loads(Path(obj_path).read_text(encoding='utf-8'))
    if ref['documentos'] != obj['documentos'] or ref['consultas'] != obj['consultas']:
        raise ValueError('Las sondas comparadas deben usar exactamente los mismos textos de entrada.')
    if ref['dimension'] != obj['dimension']:
        raise ValueError(f"Dimensiones incompatibles: {ref['dimension']} vs {obj['dimension']}.")

    def _stats(va, vb):
        cosenos = [_coseno(a, b) for a, b in zip(va, vb)]
        l2 = [_distancia_l2(a, b) for a, b in zip(va, vb)]
        max_diff = [max(abs(x - y) for x, y in zip(a, b)) for a, b in zip(va, vb)]
        return {
            'coseno_min': round(min(cosenos), 8),
            'coseno_promedio': round(sum(cosenos) / len(cosenos), 8),
            'l2_max': round(max(l2), 8),
            'diff_abs_max': round(max(max_diff), 8),
        }

    # Escenario real de migración sin reindexar: documentos indexados en referencia (0.35.0)
    # consultados en vivo con vectores de consulta del objetivo (0.40.21).
    acuerdos_top1 = 0
    acuerdos_orden = 0
    deltas_similitud = []
    for idx, (q_ref, q_obj) in enumerate(zip(ref['vectores_consultas'], obj['vectores_consultas'])):
        scores_ref = [_coseno(q_ref, d) for d in ref['vectores_documentos']]
        scores_mixto = [_coseno(q_obj, d) for d in ref['vectores_documentos']]
        orden_ref = sorted(range(len(scores_ref)), key=lambda i: scores_ref[i], reverse=True)
        orden_mix = sorted(range(len(scores_mixto)), key=lambda i: scores_mixto[i], reverse=True)
        if orden_ref[0] == orden_mix[0]:
            acuerdos_top1 += 1
        if orden_ref == orden_mix:
            acuerdos_orden += 1
        deltas_similitud.extend(abs(a - b) for a, b in zip(scores_ref, scores_mixto))

    resumen = {
        'referencia': ref['info'],
        'objetivo': obj['info'],
        'dimension': ref['dimension'],
        'digests_coinciden': (ref['info'].get('digest') is not None and ref['info'].get('digest') == obj['info'].get('digest')),
        'documentos_directo': _stats(ref['vectores_documentos'], obj['vectores_documentos']),
        'consultas_directo': _stats(ref['vectores_consultas'], obj['vectores_consultas']),
        'recuperacion_mixta_ref_docs_vs_obj_queries': {
            'consultas_evaluadas': len(ref['consultas']),
            'acuerdo_top1': acuerdos_top1,
            'acuerdo_orden_completo': acuerdos_orden,
            'delta_similitud_max': round(max(deltas_similitud), 8) if deltas_similitud else 0.0,
        },
        'reindexacion_automatica': False,
    }
    return resumen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='accion', required=True)
    p_exp = sub.add_parser('exportar')
    p_exp.add_argument('--salida', required=True)
    p_cmp = sub.add_parser('comparar')
    p_cmp.add_argument('--referencia', required=True)
    p_cmp.add_argument('--objetivo', required=True)
    args = parser.parse_args()
    if args.accion == 'exportar':
        exportar_sonda(args.salida)
    else:
        print(json.dumps(comparar_sondas(args.referencia, args.objetivo), ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
