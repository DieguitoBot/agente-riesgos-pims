"""Recuperación de artículos del Markdown aportado; soporte para riesgos, no dictamen legal."""
from mantenimiento.metricas import medir
import hashlib
import re
from pathlib import Path
from knowledge.documento_iso import normalizar
from knowledge.normalizacion import colapsar_espacios, evidencia_en_descripcion

DOCUMENTO = Path(__file__).resolve().parents[2] / 'Ley-29733.md'
TEMAS = {
    '2': ['sensible', 'salud', 'biometric', 'socioeconomic'],
    '5': ['consentimiento', 'autorizacion'],
    '6': ['finalidad', 'proposito', 'publicidad', 'marketing'],
    '7': ['excesiv', 'innecesari', 'recolecta', 'recopila', 'minimiza'],
    '8': ['conserva', 'retencion', 'sin plazo', 'indefinid', 'actualiza', 'exactitud'],
    '9': ['acceso', 'permis', 'publico', 'cifrad', 'contrasena', 'respaldo', 'seguridad'],
    '11': ['internacional', 'extranjero', 'transfronteriz'],
    '13': ['sensible', 'salud', 'biometric', 'menor', 'nino', 'adolescente'],
    '15': ['internacional', 'extranjero', 'transfronteriz'],
    '16': ['seguridad', 'acceso', 'autentic', 'cifrad', 'respaldo', 'copia', 'perdida', 'incidente', 'brecha'],
    '17': ['comparte', 'compartid', 'divulga', 'enlace publico', 'correo', 'confidencial', 'tercero'],
    '18': ['informar', 'informado', 'informacion al titular', 'derecho de informacion',
           'aviso', 'politica de privacidad', 'consentimiento'],
    '19': ['acceso del titular', 'solicitud', 'derechos', 'arco', 'copia de datos'],
    '20': ['rectifica', 'supresion', 'cancelacion', 'solicitud', 'derechos', 'arco', 'elimina'],
    '21': ['suministro', 'tercero', 'cesion'],
    '22': ['oposicion', 'oponer', 'marketing', 'publicidad', 'derechos', 'arco'],
    '23': ['automatizad', 'perfilado', 'algoritmo'],
    '28': ['banco de datos', 'inscripcion', 'registro nacional', 'obligacion'],
    '30': ['encargado', 'proveedor', 'subcontrat', 'contrato'],
}
AVISO = ('Texto aportado por el usuario, pendiente de cotejo con una versión oficial consolidada. '
         'Contiene concordancias históricas al reglamento de 2013; no se usan como normativa vigente. '
         'Las relaciones propuestas sirven para evaluar riesgos, no para certificar cumplimiento legal.')


def leer_articulos(ruta=None):
    if ruta is None:
        from db.repositorio import leer_norma
        return leer_norma("ley")
    ruta = ruta or DOCUMENTO
    texto = ruta.read_text(encoding='utf-8')
    lineas = texto.splitlines()
    patron = re.compile(r'^(?:#{1,6}\s*)?Artículo\s+(\d+)\.\s*(.*)$')
    encabezados = [(i, m[1], m[2]) for i, l in enumerate(lineas) if (m := patron.match(l))]
    articulos = {}
    for pos, (i, numero, titulo) in enumerate(encabezados):
        fin = encabezados[pos + 1][0] if pos + 1 < len(encabezados) else len(lineas)
        # Quitar concordancias históricas y encabezados del título siguiente.
        bloque = []
        for linea in lineas[i:fin]:
            if linea.startswith('CONCORDANCIAS:') or re.match(r'^## (?:TÍTULO|DISPOSICIONES)', linea):
                break
            bloque.append(linea)
        articulos[numero] = dict(articulo=numero, titulo=titulo, linea=i + 1,
                                archivo=ruta.name, texto='\n'.join(bloque).strip())
    return articulos, hashlib.sha256(texto.encode()).hexdigest()


@medir('contexto.ley')
def recuperar_contexto_legal(descripcion):
    try:
        articulos, huella = leer_articulos()
    except (OSError, UnicodeError):
        return dict(estado='no_disponible', fragmentos=[], sha256=None, mensaje=AVISO)
    from config import limites_contexto
    limites = limites_contexto()
    max_ley = limites['max_ley']
    max_chars = limites['max_chars_ley']
    texto = normalizar(descripcion)
    candidatos = [(sum(bool(re.search(r'\b' + re.escape(p), texto)) for p in palabras), numero)
                  for numero, palabras in TEMAS.items() if numero in articulos]
    candidatos.sort(key=lambda par: (-par[0], int(par[1])))
    elegidos = [numero for puntos, numero in candidatos if puntos][:max_ley]
    # El artículo 14 da contexto a las excepciones al consentimiento, sin proponer una brecha adicional.
    if '5' in elegidos and '14' in articulos and '14' not in elegidos:
        elegidos.append('14')
    fragmentos = [dict(articulos[n], texto=articulos[n]['texto'][:max_chars],
                      truncado=len(articulos[n]['texto']) > max_chars) for n in elegidos]
    return dict(estado='recuperado' if fragmentos else 'sin_coincidencias',
                fragmentos=fragmentos, sha256=huella, mensaje=AVISO)


@medir('validacion.ley')
def validar_referencias(analisis, contexto, disponible):
    referencias, avisos = [], []
    fragmentos = {f['articulo']: f for f in contexto.get('contexto_legal', {}).get('fragmentos', [])}
    riesgos = {r['riesgo'] for r in analisis['riesgos_identificados']}
    for item in analisis.get('referencias_ley', []) if disponible else []:
        fragmento = fragmentos.get(item['articulo'])
        cita = colapsar_espacios(item['cita_normativa'])
        if (not fragmento or not 20 <= len(cita) <= 160
                or cita not in colapsar_espacios(fragmento['texto'])
                or cita in (colapsar_espacios(fragmento['texto'].splitlines()[0]), fragmento['titulo'])
                or item['riesgo'] not in riesgos
                or not evidencia_en_descripcion(item['evidencia'], contexto['descripcion'])):
            avisos.append('Se omitió una referencia legal sin artículo recuperado, cita verificable o hecho vinculado al riesgo.')
            continue
        huella = contexto.get('contexto_legal', {}).get('sha256')
        extra = {'sha256': huella} if huella else {}
        referencias.append(dict(item, titulo=fragmento['titulo'], archivo=fragmento['archivo'],
            linea=fragmento['linea'], fuente='/api/fuente-ley/' + item['articulo'],
            estado='Posible brecha relacionada con el riesgo; pendiente de verificación', **extra))
    return referencias, avisos
