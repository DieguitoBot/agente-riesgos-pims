"""Valida procedencia literal; la relación semántica sigue requiriendo revisión."""

from knowledge.normalizacion import (
    colapsar_espacios as normalizar,
    evidencia_en_descripcion,
)
from mantenimiento.metricas import medir


@medir('validacion.rag')
def validar_citas_rag(analisis, contexto):
    fuentes = {
        f['id']: f
        for f in contexto.get('contexto_rag', {}).get('fragmentos', [])
    }

    riesgos = {
        r['riesgo']
        for r in analisis['riesgos_identificados']
    }

    referencias, avisos = [], []
    minimo_ev = max(1, min(8, len(normalizar(contexto['descripcion']))))

    for item in analisis.get('referencias_rag', []):
        f = fuentes.get(item.get('fuente_id'))
        cita = normalizar(item.get('cita', ''))

        if (
            not f
            or not 20 <= len(cita) <= 240
            or cita not in normalizar(f['texto'])
            or item.get('riesgo') not in riesgos
            or not evidencia_en_descripcion(
                item.get('evidencia', ''),
                contexto['descripcion'],
                minimo=minimo_ev
            )
            or not item.get('aplicacion', '').strip()
        ):
            avisos.append(
                'Se omitió una relación RAG sin cita literal, '
                'fuente recuperada o hecho del escenario.'
            )
            continue

        trazabilidad = {
            k: f[k]
            for k in (
                'codigo_documental',
                'version',
                'sha256',
                'localizador',
                'seccion',
                'simulado',
                'aprobacion',
                'relevancia',
                'similitud',
                'metodo',
                'categoria',
                'tipo_fuente',
                'estado_ocr',
                'correccion_ocr'
            )
            if k in f
        }

        if f.get('sha256'):
            trazabilidad['fuente'] = (
                f"/api/fuente-rag/{f['sha256']}/{f['fragmento']}"
            )

        referencias.append(
            dict(
                item,
                **trazabilidad,
                cita=cita,
                archivo=f['archivo'],
                pagina=f['pagina'],
                fragmento=f['fragmento'],
                estado='Cita cotejada con el fragmento; aplicabilidad por revisar'
            )
        )

    if fuentes and not referencias:
        avisos.append(
            'Se recuperaron documentos, pero el modelo no aportó '
            'relaciones RAG con citas verificables.'
        )

    return referencias, list(dict.fromkeys(avisos))
