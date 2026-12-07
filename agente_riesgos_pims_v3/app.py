from hashlib import sha256
import re
from pathlib import Path
import time
from uuid import UUID

import experimento as gestion
import trabajos as cola_trabajos

from flask import Flask, g, render_template, request, jsonify, Response, make_response
from knowledge.documento_iso import leer_secciones
from knowledge.documento_ley import leer_articulos, AVISO
from knowledge.controles_iso import CONTROLES
from db.entorno import modo
from db.repositorio import inventario, BaseNoDisponible
from llm.ollama_client import consultar_estado
from seguridad_documental import acceso_documental
from skills.evaluacion_riesgo import evaluar_riesgo
from seguridad_vps import instalar, limitar_evaluacion, requiere_permiso_vps

app = Flask(__name__)
# El lanzador local no usa debug: recargar HTML editado sin retener plantillas antiguas.
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['MAX_CONTENT_LENGTH'] = 1024 * 1024
instalar(app)


@app.get('/health/live')
def salud_proceso():
    return jsonify(status='alive')


@app.get('/health/ready')
def salud_dependencias():
    from db.entorno import sql_entorno
    from db.repositorio import conectar
    import os
    estado = consultar_estado()
    modelo_embed = os.getenv('RAG_EMBED_MODEL', 'embeddinggemma')
    tag_embed = modelo_embed if ':' in modelo_embed.rsplit('/',1)[-1] else modelo_embed+':latest'
    embeddings = tag_embed in estado.get('modelos_instalados', [])
    corpus = False
    asincrono = False
    try:
        with conectar() as con:
            tipos = {fila[0] for fila in con.execute(sql_entorno('SELECT DISTINCT tipo FROM pims_riesgos.fragmentos'))}
            vectores = con.execute(sql_entorno('SELECT count(*) FROM pims_riesgos.fragmentos WHERE embedding IS NOT NULL AND modelo_embedding=%s'), (modelo_embed,)).fetchone()[0]
            con.execute(sql_entorno('SELECT id FROM gestitel_experimental.evaluaciones LIMIT 0'))
            corpus = {'iso','ley','rag'} <= tipos and vectores > 0
            try:
                with con.transaction():
                    con.execute(sql_entorno('SELECT id FROM gestitel_experimental.trabajos_evaluacion LIMIT 0'))
                asincrono = True
            except Exception:
                asincrono = False
    except BaseNoDisponible:
        pass
    listo = bool(estado.get('ollama') and embeddings and corpus)
    return jsonify(ready=listo, generacion=bool(estado.get('ollama')), embeddings=embeddings,
                   corpus=corpus, asincrono_disponible=asincrono), 200 if listo else 503


@app.route("/")
def inicio():
    versiones = {
        nombre: sha256((Path(app.static_folder) / nombre).read_bytes()).hexdigest()[:16]
        for nombre in ('css/style.css', 'js/app.js', 'css/experimento.css', 'js/experimento.js')
    }
    respuesta = make_response(render_template("index.html", versiones=versiones, entorno=modo()))
    respuesta.cache_control.no_store = True
    return respuesta


@app.get('/api/documentos')
@acceso_documental
def api_documentos():
    try:
        return jsonify(almacenamiento='PostgreSQL', documentos=inventario())
    except BaseNoDisponible:
        return jsonify(error='Base documental no disponible.'), 503


@app.get('/api/fuente-rag/<huella>/<int:fragmento>')
@acceso_documental
def fuente_rag(huella, fragmento):
    if not re.fullmatch(r'[0-9a-f]{64}', huella):
        return jsonify(error='Huella inválida.'), 404
    from db.repositorio import leer_fuente_rag
    try:
        fuente = leer_fuente_rag(huella, str(fragmento))
    except BaseNoDisponible:
        return jsonify(error='Base documental no disponible.'), 503
    if not fuente:
        return jsonify(error='Fuente o versión no disponible en el corpus vigente.'), 404
    return jsonify(fuente=fuente, sha256=huella)


@app.route("/api/status")
def api_status():
    return jsonify(consultar_estado())


def _estado_ui():
    """Estado autenticado y mínimo para la interfaz web sin exponer rutas internas ni secretos."""
    import os
    from db.entorno import sql_entorno
    from db.repositorio import conectar

    estado_ollama = consultar_estado()
    modelo_embed = os.getenv('RAG_EMBED_MODEL', 'embeddinggemma')
    tag_embed = modelo_embed if ':' in modelo_embed.rsplit('/', 1)[-1] else modelo_embed + ':latest'
    instalados = estado_ollama.get('modelos_instalados', [])
    embeddings_disponible = tag_embed in instalados or modelo_embed in instalados
    modelos_generacion = [m for m in instalados if m not in (tag_embed, modelo_embed)]
    if estado_ollama.get('modelo') and estado_ollama.get('modelo') not in modelos_generacion and estado_ollama.get('modelo_disponible'):
        modelos_generacion.insert(0, estado_ollama['modelo'])

    base_disponible = False
    corpus_completo = False
    documentos_count = 0
    asincrono_disponible = False
    generando = False
    trabajos_pendientes = 0
    try:
        with conectar() as con:
            base_disponible = True
            documentos_count = con.execute(
                sql_entorno('SELECT count(*) FROM pims_riesgos.documentos')
            ).fetchone()[0]
            tipos = {fila[0] for fila in con.execute(sql_entorno('SELECT DISTINCT tipo FROM pims_riesgos.fragmentos'))}
            vectores = con.execute(
                sql_entorno('SELECT count(*) FROM pims_riesgos.fragmentos WHERE embedding IS NOT NULL AND modelo_embedding=%s'),
                (modelo_embed,),
            ).fetchone()[0]
            corpus_completo = {'iso', 'ley', 'rag'} <= tipos and vectores > 0
            try:
                with con.transaction():
                    en_curso = con.execute(
                        sql_entorno("SELECT count(*) FROM gestitel_experimental.trabajos_evaluacion WHERE estado='en_curso'")
                    ).fetchone()[0]
                    trabajos_pendientes = con.execute(
                        sql_entorno("SELECT count(*) FROM gestitel_experimental.trabajos_evaluacion WHERE estado='pendiente'")
                    ).fetchone()[0]
                asincrono_disponible = True
                generando = en_curso > 0
            except Exception:
                asincrono_disponible = False
    except BaseNoDisponible:
        base_disponible = False

    ollama_conectado = bool(estado_ollama.get('ollama_conectado'))
    modelo_disponible = bool(estado_ollama.get('modelo_disponible'))
    modelo_cargado = bool(estado_ollama.get('modelo_cargado'))

    if ollama_conectado and generando:
        estado_general = 'generando'
        resumen = 'Modelo generando una respuesta actualmente.'
    elif ollama_conectado and modelo_disponible and base_disponible:
        estado_general = 'disponible'
        resumen = (
            'Servicio disponible; modelo cargado en memoria.'
            if modelo_cargado
            else 'Servicio disponible; modelo listo para cargar al evaluar.'
        )
    elif not ollama_conectado or not base_disponible:
        estado_general = 'temporalmente_no_disponible'
        if not ollama_conectado and not base_disponible:
            resumen = 'Servicio temporalmente no disponible: sin conexión con Ollama ni con PostgreSQL.'
        elif not ollama_conectado:
            resumen = 'Servicio temporalmente no disponible: Ollama no responde en este momento.'
        else:
            resumen = 'Servicio temporalmente no disponible: base documental PostgreSQL no disponible.'
    else:
        estado_general = 'degradado'
        resumen = estado_ollama.get('mensaje') or 'Ollama conectado, pero el modelo configurado no está instalado.'

    return {
        'servicio_disponible': True,
        'estado_general': estado_general,
        'resumen': resumen,
        'ollama': modelo_disponible,
        'ollama_conectado': ollama_conectado,
        'modelo': estado_ollama.get('modelo'),
        'modelo_disponible': modelo_disponible,
        'modelo_cargado': modelo_cargado,
        'generando': generando,
        'trabajos_pendientes': trabajos_pendientes,
        'modelos_instalados': instalados,
        'modelos_generacion': modelos_generacion,
        'modelos_cargados': estado_ollama.get('modelos_cargados', []),
        'embeddings_disponible': embeddings_disponible,
        'base_documental_disponible': base_disponible,
        'corpus_completo': corpus_completo,
        'documentos_count': documentos_count,
        'asincrono_disponible': asincrono_disponible,
        'modo_ejecucion': 'asincrono' if asincrono_disponible else 'sincrono',
        'timeout_segundos': estado_ollama.get('timeout_segundos'),
        'perfil_inferencia': estado_ollama.get('perfil_inferencia'),
        'mensaje': estado_ollama.get('mensaje'),
    }


@app.get('/api/estado')
@requiere_permiso_vps('evaluaciones:leer')
def api_estado_ui():
    return jsonify(_estado_ui())


@app.route("/api/evaluar", methods=["POST"])
@limitar_evaluacion
def api_evaluar():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify({"error": "Envía un objeto JSON válido con los datos de evaluación."}), 400
    inicio = time.monotonic()
    try:
        resultado = evaluar_riesgo(
            descripcion=datos.get("descripcion"),
            probabilidad=datos.get("probabilidad"),
            impacto=datos.get("impacto"),
            categorias=datos.get("categorias"),
            rol_privacidad=datos.get("rol_privacidad", "no_definido"),
            modelo=datos.get("modelo"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if getattr(g, 'trazabilidad', None):
        resultado['trazabilidad'] = dict(g.trazabilidad)
    if datos.get("exigir_ia") is True and not resultado["llm_disponible"]:
        return jsonify(error=resultado["mensaje"], codigo="ia_no_disponible",
                       resultado_preliminar=resultado), 503
    if resultado.get('reporte_ia_generado'):
        try:
            resultado['experimento_id'] = gestion.guardar_evaluacion(
                resultado, time.monotonic() - inicio)
        except BaseNoDisponible:
            return jsonify(error='El análisis terminó, pero no pudo guardarse en PIMS v3. Intenta de nuevo.'), 503
    return jsonify(resultado)


def _contexto_asincrono():
    actor = getattr(g, 'actor', None) or 'local'
    trazabilidad = dict(getattr(g, 'trazabilidad', None) or {})
    if not getattr(g, 'acceso_vps', False):
        for cabecera, campo in (
            ('X-Request-ID', 'request_id'),
            ('X-Correlation-ID', 'correlation_id'),
            ('X-Execution-ID', 'execution_id'),
        ):
            valor = request.headers.get(cabecera)
            if valor:
                try:
                    trazabilidad[campo] = str(UUID(valor))
                except (ValueError, AttributeError) as exc:
                    raise ValueError('Identificador de trazabilidad inválido.') from exc
    return actor, trazabilidad, request.headers.get('Idempotency-Key')


@app.post('/api/evaluaciones/asincronas')
def api_crear_evaluacion_asincrona():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify({'error': 'Envía un objeto JSON válido con los datos de evaluación.'}), 400
    try:
        actor, trazabilidad, clave = _contexto_asincrono()
        trabajo = cola_trabajos.crear_trabajo(
            datos, actor=actor, clave_idempotencia=clave, trazabilidad=trazabilidad
        )
    except cola_trabajos.ConflictoIdempotencia as exc:
        return jsonify(error=str(exc), codigo='conflicto_idempotencia'), 409
    except cola_trabajos.RegistroIdempotenciaLleno as exc:
        return jsonify(error=str(exc), codigo='idempotencia_saturada'), 429, {'Retry-After': '60'}
    except cola_trabajos.ColaLlena as exc:
        return jsonify(error=str(exc), codigo='cola_llena'), 429, {'Retry-After': '30'}
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except BaseNoDisponible:
        return jsonify(error='No se pudo registrar el trabajo en PostgreSQL.'), 503
    cabeceras = {'Location': trabajo['consulta_url']}
    if trabajo['estado'] in ('pendiente', 'en_curso'):
        cabeceras['Retry-After'] = '5'
    if trabajo.get('reutilizado'):
        cabeceras['X-Idempotent-Replay'] = 'true'
    return jsonify(trabajo), 202, cabeceras


@app.get('/api/evaluaciones/asincronas')
def api_listar_evaluaciones_asincronas():
    limite_raw = request.args.get('limite', '50')
    try:
        limite = int(limite_raw)
    except ValueError:
        return jsonify(error='El parámetro limite debe ser un entero positivo.'), 400
    if limite < 1:
        return jsonify(error='El parámetro limite debe ser un entero positivo.'), 400
    actor = getattr(g, 'actor', None) or 'local'
    try:
        return jsonify(trabajos=cola_trabajos.listar_trabajos(limite=limite, actor=actor))
    except BaseNoDisponible:
        return jsonify(error='La base de trabajos no está disponible.'), 503


@app.get('/api/evaluaciones/asincronas/<trabajo_id>')
def api_consultar_evaluacion_asincrona(trabajo_id):
    actor = getattr(g, 'actor', None) or 'local'
    try:
        trabajo = cola_trabajos.obtener_trabajo(trabajo_id, actor=actor)
    except cola_trabajos.AccesoDenegadoTrabajo as exc:
        return jsonify(error=str(exc), codigo='acceso_denegado'), 403
    except cola_trabajos.TrabajoNoEncontrado as exc:
        return jsonify(error=str(exc)), 404
    except BaseNoDisponible:
        return jsonify(error='La base de trabajos no está disponible.'), 503
    cabeceras = {'Retry-After': '5'} if trabajo['estado'] in ('pendiente', 'en_curso') else {}
    return jsonify(trabajo), 200, cabeceras


@app.post('/api/evaluaciones/asincronas/<trabajo_id>/cancelar')
def api_cancelar_evaluacion_asincrona(trabajo_id):
    actor = getattr(g, 'actor', None) or 'local'
    try:
        payload, codigo = cola_trabajos.solicitar_cancelacion(trabajo_id, actor=actor)
    except cola_trabajos.AccesoDenegadoTrabajo as exc:
        return jsonify(error=str(exc), codigo='acceso_denegado'), 403
    except cola_trabajos.TrabajoNoEncontrado as exc:
        return jsonify(error=str(exc)), 404
    except BaseNoDisponible:
        return jsonify(error='La base de trabajos no está disponible.'), 503
    return jsonify(payload), codigo


@app.get('/api/fuente-iso/<codigo>')
@acceso_documental
def fuente_iso(codigo):
    control = CONTROLES.get(codigo)
    if not control and not re.fullmatch(r'(?:4\.3|6\.1\.[23]|8\.[23]|[AB]\.[123](?:\.\d+){0,2})',codigo):
        return jsonify(error='Control no incluido en el catálogo.'), 404
    try:
        seccion=control['guia'] if control else codigo
        huella=request.args.get('sha256')
        if huella:
            if not re.fullmatch(r'[a-f0-9]{64}',huella):return jsonify(error='Huella inválida.'),400
            from db.repositorio import leer_seccion_iso
            fragmento=leer_seccion_iso(seccion,huella)
        else:
            secciones, huella = leer_secciones()
            fragmento = secciones.get(seccion)
    except BaseNoDisponible:
        return jsonify(error='Base documental no disponible.'), 503
    except (OSError, UnicodeError, StopIteration):
        fragmento = None
    if not fragmento:
        return jsonify(error='Sección no disponible en PostgreSQL.'), 404
    texto = (f"Fuente: {fragmento['archivo']} · página OCR {fragmento['pagina']} · línea {fragmento['linea']}\n"
             f"SHA256: {huella}\nTexto OCR aportado por el usuario, pendiente de cotejo con el PDF.\n\n"
             + fragmento['texto'])
    return Response(texto, content_type='text/plain; charset=utf-8',
                    headers={'X-Content-Type-Options': 'nosniff'})


@app.get('/api/fuente-ley/<numero>')
@acceso_documental
def fuente_ley(numero):
    try:
        articulos, huella = leer_articulos()
        articulo = articulos.get(numero)
    except BaseNoDisponible:
        return jsonify(error='Base documental no disponible.'), 503
    except (OSError, UnicodeError):
        articulo = None
    if not articulo:
        return jsonify(error='Artículo no disponible en PostgreSQL.'), 404
    return Response(f"Fuente: {articulo['archivo']} · línea {articulo['linea']}\nSHA256: {huella}\n{AVISO}\n\n{articulo['texto']}",
                    content_type='text/plain; charset=utf-8', headers={'X-Content-Type-Options': 'nosniff'})


@app.errorhandler(gestion.NoEncontrado)
def no_encontrado(error):
    return jsonify(error=str(error)), 404


@app.errorhandler(gestion.Conflicto)
def conflicto(error):
    return jsonify(error=str(error)), 409


@app.get('/api/experimento/evaluaciones')
@requiere_permiso_vps('evaluaciones:leer')
def historial():
    limite_raw = request.args.get('limite', '100')
    try:
        limite = int(limite_raw)
    except ValueError:
        return jsonify(error='El parámetro limite debe ser un entero positivo.'), 400
    if limite < 1:
        return jsonify(error='El parámetro limite debe ser un entero positivo.'), 400
    try:
        return jsonify(evaluaciones=gestion.listar_evaluaciones(limite=limite))
    except BaseNoDisponible:
        return jsonify(error='La base de PIMS v3 no está disponible.'), 503


@app.get('/api/experimento/planes/<int:plan_id>/cambios')
@requiere_permiso_vps('planes:leer')
def historial_cambios_plan(plan_id):
    try:
        return jsonify(cambios=gestion.listar_cambios_plan(plan_id))
    except BaseNoDisponible:
        return jsonify(error='La base de PIMS v3 no está disponible.'), 503


@app.get('/api/experimento/evaluaciones/<evaluacion>')
@requiere_permiso_vps('evaluaciones:leer')
def detalle_experimental(evaluacion):
    try:
        detalle = gestion.obtener_evaluacion(evaluacion)
        detalle['comparacion'] = gestion.comparar(detalle)
        return jsonify(detalle)
    except BaseNoDisponible:
        return jsonify(error='La base de PIMS v3 no está disponible.'), 503


@app.put('/api/experimento/planes/<int:plan_id>')
@requiere_permiso_vps('planes:escribir')
def editar_plan(plan_id):
    try:
        return jsonify(gestion.actualizar_plan(plan_id, request.get_json(silent=True)))
    except gestion.Conflicto:
        raise
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except BaseNoDisponible:
        return jsonify(error='No se pudo guardar el plan.'), 503


@app.get('/api/experimento/evaluaciones/<evaluacion>/reporte')
@requiere_permiso_vps('reportes:leer')
def exportar_experimento(evaluacion):
    formato = request.args.get('formato', 'txt')
    if formato not in ('txt', 'base', 'csv', 'html'):
        return jsonify(error='Formato no admitido.'), 400
    try:
        detalle = gestion.obtener_evaluacion(evaluacion)
    except BaseNoDisponible:
        return jsonify(error='La base de PIMS v3 no está disponible.'), 503
    if formato=='html':
        from skills.reporte import preparar_reporte
        resultado=dict(detalle['resultado'])
        resultado.setdefault('evaluacion_id',detalle['id'])
        resultado.setdefault('fecha_evaluacion',detalle['creado'])
        return render_template('reporte.html',documento=preparar_reporte(resultado),
                               resultado=resultado,planes=detalle['planes'])
    contenido = (gestion.exportar_csv(detalle) if formato == 'csv' else
                 detalle['reporte_base'] if formato == 'base' else gestion.reporte_experimental(detalle))
    extension = 'csv' if formato == 'csv' else 'txt'
    return Response(contenido, content_type=('text/csv' if formato == 'csv' else 'text/plain')+'; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="pims-v3-{detalle["id"]}-{formato}.{extension}"',
                             'X-Content-Type-Options': 'nosniff'})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8180)
