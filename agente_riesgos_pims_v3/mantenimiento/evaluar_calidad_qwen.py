"""Procedimiento reproducible de validación real de calidad Qwen (false vs true).

Ejecutar únicamente de forma explícita contra un entorno con corpus documental real
y motor Ollama real (p. ej. ensayo controlado en Contabo). No modifica el corpus,
no reindexa y no establece automáticamente OLLAMA_THINK como definitivo.
"""
import argparse
import json
import os
from pathlib import Path
import resource
import time
import requests

from config import obtener_configuracion
from llm import ollama_client
from skills.evaluacion_riesgo import evaluar_riesgo
from skills.reporte import generar_reporte, preparar_reporte
import experimento as gestion

CASOS_REPRESENTATIVOS = [
    {
        'id': 'caso_01_acceso_matricula',
        'descripcion': (
            'TRA-001 / ACT-001 / RIE-001: el sistema académico de matrícula permite acceso '
            'a expedientes personales de estudiantes mediante cuentas compartidas y permisos '
            'excesivos sin autenticación robusta ni revisión periódica de privilegios.'
        ),
        'probabilidad': 4, 'impacto': 4,
        'categorias': ['Identificación', 'Datos académicos'],
        'rol_privacidad': 'responsable',
    },
    {
        'id': 'caso_02_bienestar_sensibles',
        'descripcion': (
            'TRA-002 / ACT-002: fichas socioeconómicas y constancias de salud estudiantil '
            'de bienestar universitario se envían por correo personal en texto plano y sin '
            'cifrado hacia personal temporal sin acuerdo de confidencialidad documentado.'
        ),
        'probabilidad': 3, 'impacto': 5,
        'categorias': ['Datos sensibles', 'Salud', 'Datos socioeconómicos'],
        'rol_privacidad': 'responsable',
    },
    {
        'id': 'caso_03_biblioteca_retencion',
        'descripcion': (
            'TRA-003 / ACT-003: el historial de préstamos y sanciones de biblioteca conserva '
            'datos personales de egresados de forma indefinida, sin plazo de retención ni '
            'procedimiento de eliminación o anonimización.'
        ),
        'probabilidad': 3, 'impacto': 3,
        'categorias': ['Identificación', 'Historial académico'],
        'rol_privacidad': 'responsable',
    },
    {
        'id': 'caso_04_encargado_respaldo',
        'descripcion': (
            'Un proveedor externo que opera como encargado del tratamiento almacena copias '
            'de registros académicos en un servidor sin copia de seguridad verificada ni '
            'control de acceso segregado, exponiendo los registros a pérdida o consulta indebida.'
        ),
        'probabilidad': 3, 'impacto': 4,
        'categorias': ['Identificación', 'Datos académicos'],
        'rol_privacidad': 'encargado',
    },
    {
        'id': 'caso_05_exposicion_enlace_publico',
        'descripcion': (
            'Un archivo compartido con listados de beneficiarios de becas, DNI y correos '
            'institucionales quedó publicado mediante un enlace público accesible desde '
            'internet sin control de acceso.'
        ),
        'probabilidad': 4, 'impacto': 5,
        'categorias': ['Identificación', 'Contacto', 'Datos socioeconómicos'],
        'rol_privacidad': 'ambos',
    },
]


def _metadatos_ollama():
    cfg = obtener_configuracion()
    salida = {'modelo': cfg['modelo'], 'num_ctx': cfg['num_ctx'], 'num_predict': cfg['num_predict'],
              'num_thread': cfg['num_thread'], 'digest': None, 'version_ollama': None}
    with requests.Session() as s:
        s.trust_env = False
        r_ver = s.get(cfg['url'] + '/api/version', timeout=5, allow_redirects=False)
        if r_ver.ok:
            salida['version_ollama'] = r_ver.json().get('version')
        r_tags = s.get(cfg['url'] + '/api/tags', timeout=5, allow_redirects=False)
        if r_tags.ok:
            nombre = cfg['modelo'] if ':' in cfg['modelo'].rsplit('/', 1)[-1] else cfg['modelo'] + ':latest'
            for item in r_tags.json().get('models', []):
                if nombre in (item.get('name'), item.get('model')):
                    salida['digest'] = item.get('digest')
                    break
    return salida


def _evaluar_con_telemetria(caso, think_modo):
    original_solicitar = ollama_client._solicitar
    llamadas = []

    def _envuelto(metodo, ruta, config, **kwargs):
        t0 = time.perf_counter()
        resp = original_solicitar(metodo, ruta, config, **kwargs)
        if metodo == 'POST' and ruta == '/api/chat' and isinstance(resp, dict):
            llamadas.append({
                'segundos': round(time.perf_counter() - t0, 3),
                'done': resp.get('done'),
                'done_reason': resp.get('done_reason'),
                'eval_count': resp.get('eval_count'),
                'prompt_eval_count': resp.get('prompt_eval_count'),
                'load_duration_ms': round((resp.get('load_duration') or 0) / 1e6, 2),
                'eval_duration_s': round((resp.get('eval_duration') or 0) / 1e9, 3),
                'think_enviado': kwargs.get('json', {}).get('think'),
                'num_ctx_enviado': kwargs.get('json', {}).get('options', {}).get('num_ctx'),
            })
        return resp

    anterior = os.environ.get('OLLAMA_THINK')
    os.environ['OLLAMA_THINK'] = think_modo
    ollama_client._solicitar = _envuelto
    inicio = time.perf_counter()
    try:
        res = evaluar_riesgo(
            descripcion=caso['descripcion'],
            probabilidad=caso['probabilidad'],
            impacto=caso['impacto'],
            categorias=caso['categorias'],
            rol_privacidad=caso['rol_privacidad'],
        )
    finally:
        ollama_client._solicitar = original_solicitar
        if anterior is None:
            os.environ.pop('OLLAMA_THINK', None)
        else:
            os.environ['OLLAMA_THINK'] = anterior

    duracion = round(time.perf_counter() - inicio, 3)
    rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    reporte_txt = res.get('reporte_texto', '')
    detalle_sintetico = {
        'id': res['evaluacion_id'], 'creado': res['fecha_evaluacion'],
        'resultado': res, 'reporte_base': reporte_txt,
        'planes': [{
            'codigo': f'R-{i:02}', 'riesgo': r['riesgo'], 'hecho': r.get('evidencia', ''),
            'amenaza': r.get('amenaza', ''), 'vulnerabilidad': r.get('vulnerabilidad', ''),
            'medida': r.get('medida_concreta', ''), 'verificacion': r.get('verificacion', ''),
            'prioridad': r.get('prioridad', ''), 'referencias': gestion.referencias_riesgo(res, r['riesgo']),
            'responsable': '', 'area': '', 'fecha_inicio': None, 'fecha_fin': None,
            'estado': 'propuesto', 'evidencia_verificacion': '', 'verificado_por': '',
            'fecha_verificacion': None, 'probabilidad_residual': None, 'impacto_residual': None,
            'version': 1, 'actividades': [{'descripcion': r.get('medida_concreta', ''), 'responsable': '', 'fecha_fin': None, 'completada': False}],
        } for i, r in enumerate(res.get('analisis_ia', {}).get('riesgos_identificados', []), 1)],
    }
    reporte_exp = gestion.reporte_experimental(detalle_sintetico)
    reporte_csv = gestion.exportar_csv(detalle_sintetico)
    doc_html = preparar_reporte(res)
    return {
        'caso_id': caso['id'],
        'think': think_modo,
        'duracion_total_s': duracion,
        'llm_disponible': bool(res.get('llm_disponible')),
        'reporte_ia_generado': bool(res.get('reporte_ia_generado')),
        'puntaje': res.get('puntaje'),
        'nivel': res.get('nivel'),
        'riesgos_count': len(res.get('analisis_ia', {}).get('riesgos_identificados', [])),
        'referencias_iso': len(res.get('referencias_iso', [])),
        'referencias_ley': len(res.get('referencias_ley', [])),
        'referencias_rag': len(res.get('referencias_rag', [])),
        'fuentes_rag_recuperadas': len(res.get('fuentes_rag', [])),
        'indicadores_riesgo': len(res.get('indicadores_riesgo', [])),
        'alertas_contenido': len(res.get('alertas_contenido', [])),
        'truncamientos': sum(1 for x in llamadas if x.get('done_reason') == 'length'),
        'llamadas_ollama': llamadas,
        'reportes_bytes': {
            'base': len(reporte_txt.encode('utf-8')),
            'txt': len(reporte_exp.encode('utf-8')),
            'csv': len(reporte_csv.encode('utf-8')),
            'html_secciones': len(doc_html.get('secciones', [])),
        },
        'rss_proceso_mib': round(rss_kb / 1024.0, 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--modos', default='false,true', help='Lista separada por comas de OLLAMA_THINK (p. ej. false,true)')
    parser.add_argument('--salida', required=True, help='Ruta de archivo JSON donde guardar el resumen comparativo')
    args = parser.parse_args()
    os.environ.setdefault('OLLAMA_NUM_CTX', '32768')
    modos = [m.strip().lower() for m in args.modos.split(',') if m.strip()]
    informe = {
        'origen': 'validacion_real_ollama',
        'nota': 'No imprime normativa privada ni secretos. Registrar docker stats --no-stream en paralelo para CPU/RAM del contenedor Ollama.',
        'entorno_ollama': _metadatos_ollama(),
        'resultados': [],
    }
    for modo_think in modos:
        for caso in CASOS_REPRESENTATIVOS:
            informe['resultados'].append(_evaluar_con_telemetria(caso, modo_think))
    Path(args.salida).write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'archivo': args.salida, 'muestras': len(informe['resultados']), 'modelo': informe['entorno_ollama']}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
