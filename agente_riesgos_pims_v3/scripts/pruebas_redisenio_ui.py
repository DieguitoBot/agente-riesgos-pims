"""Valida el rediseño con Chromium y endpoints locales; no edita planes persistidos.

Reproduce una respuesta real guardada al probar el formulario para evitar generar
IA repetida. Historial, documentos, referencias y exportaciones se leen del servidor.
Los errores, cancelación y guardado del editor usan respuestas controladas explícitas.
Ejecutar desde agente_riesgos_pims_v3 con .venv/bin/python scripts/pruebas_redisenio_ui.py.
"""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE = Path(__file__).resolve().parents[1]
CAPTURAS = BASE.parent / 'docs/entrega_final/capturas_ui'
SALIDA = BASE / 'datos/redisenio_ui'

# Text contrast audit for visible, enabled text; ignores images and placeholders.
CONTRASTE = """() => {
 const rgb=s=>(s.match(/[\\d.]+/g)||[]).map(Number);
 const lum=a=>a.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
 const errores=[]; let comprobados=0;
 for(const el of document.querySelectorAll('body *')) {
  if(!el.getClientRects().length || ![...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()) || el.closest('button:disabled') || el.closest('svg')) continue;
  const s=getComputedStyle(el); if(s.visibility==='hidden')continue;
  let colorFondo=[255,255,255]; const padres=[];
  for(let p=el;p;p=p.parentElement) padres.unshift(p);
  for(const p of padres){const c=rgb(getComputedStyle(p).backgroundColor);const a=c[3]??1;if(c.length>=3)colorFondo=c.slice(0,3).map((v,i)=>v*a+colorFondo[i]*(1-a));}
  const fg=rgb(s.color); const l1=lum(fg),l2=lum(colorFondo); const ratio=(Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05);
  const size=parseFloat(s.fontSize); const grande=size>=24||(size>=18.66&&parseInt(s.fontWeight)>=700); comprobados++;
  if(ratio<(grande?3:4.5))errores.push({texto:el.textContent.trim().slice(0,70),ratio:ratio.toFixed(2),fg:s.color,bg:colorFondo});
 }
 return {comprobados,errores};
}"""

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8185')
    parser.add_argument('--chromium', default='/opt/brave.com/brave/brave')
    args = parser.parse_args()
    CAPTURAS.mkdir(parents=True, exist_ok=True); SALIDA.mkdir(parents=True, exist_ok=True)
    fixture = BASE / 'datos/consolidacion/funcional/caso_1.json'
    nuevo = SALIDA / 'evaluacion_real.json'
    if nuevo.exists() and json.loads(nuevo.read_text())['http'] == 200: fixture = nuevo
    caso = json.loads(fixture.read_text()); respuesta = caso['respuesta']; entrada = caso['entrada']
    ident = respuesta['experimento_id']
    evidencia = dict(fixture=str(fixture.relative_to(BASE)), formulario='Respuesta real guardada reproducida; sin nueva inferencia en navegador', errores_js=[], responsive=[], contraste=[], controles=[])
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width':1440,'height':1000}, locale='es-PE', reduced_motion='reduce', base_url=args.url)
        page.on('pageerror', lambda error: evidencia['errores_js'].append(str(error)))
        page.goto(args.url, wait_until='networkidle')
        docs = page.request.get(args.url+'/api/documentos'); assert docs.status == 200
        historial = page.request.get(args.url+'/api/experimento/evaluaciones'); assert historial.status == 200
        expect(page.locator('#total-documentos')).to_have_text(str(len(docs.json()['documentos'])))
        expect(page.locator('#total-evaluaciones')).to_have_text(str(len(historial.json()['evaluaciones'])))
        page.screenshot(path=str(CAPTURAS/'agente_workspace_1440.png'))
        expect(page.locator('#formRiesgo')).to_be_visible()
        expect(page.locator('#contenido-evidencia .evidencia-item')).to_have_count(0)
        page.locator('#tab-evaluacion').focus(); page.keyboard.press('ArrowDown'); expect(page.locator('#tab-historial')).to_be_focused()
        page.keyboard.press('End'); expect(page.locator('#tab-reportes')).to_be_focused()
        page.keyboard.press('Home'); expect(page.locator('#tab-evaluacion')).to_be_focused()
        page.locator('#alternar-sidebar').click(); expect(page.locator('#alternar-sidebar')).to_have_attribute('aria-expanded','false')
        page.set_viewport_size({'width':390,'height':844}); assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.set_viewport_size({'width':1440,'height':1000}); page.locator('#alternar-sidebar').click()
        evidencia['controles'].append('Teclado: flechas, Home/End y sidebar colapsada al cambiar a móvil')
        for tab in ['medidas','reportes']:
            page.locator('#tab-'+tab).click()
            if tab=='reportes': expect(page.locator('#exportar-reporte')).to_be_disabled()
            else: expect(page.locator('#vacio-'+tab)).to_be_visible()
        page.locator('#tab-evaluacion').click()
        submit=page.locator('#formRiesgo button[type=submit]'); submit.click()
        assert not page.locator('#descripcion').evaluate('(e)=>e.validity.valid')
        for p in range(1,6):
            for i in range(1,6):
                page.locator('#probabilidad').select_option(str(p));page.locator('#impacto').select_option(str(i))
                nivel='Crítico' if p*i>=20 else 'Alto' if p*i>=12 else 'Medio' if p*i>=6 else 'Bajo'
                expect(page.locator('#nivel-previo')).to_have_text(f'{nivel.upper()} · {p*i}/25')
        evidencia['controles'].append('25 combinaciones P×I y validación HTML de campo requerido')
        page.locator('#descripcion').fill(entrada['descripcion']); page.locator('#probabilidad').select_option(str(entrada['probabilidad'])); page.locator('#impacto').select_option(str(entrada['impacto']))
        page.locator('#rol_privacidad').select_option(entrada.get('rol_privacidad','responsable'))
        for categoria in entrada.get('categorias',[]): page.locator(f'#formRiesgo input[value="{categoria}"]').check()
        page.screenshot(path=str(CAPTURAS/'despues_evaluacion_1440.png'),full_page=True)
        pendientes=[]
        page.route('**/api/evaluar',lambda route:pendientes.append(route))
        submit.click(); page.wait_for_timeout(100)
        expect(submit).to_be_disabled(); expect(page.locator('#progreso-analisis')).to_contain_text('IA local')
        page.locator('#formRiesgo').evaluate('(f)=>f.dispatchEvent(new Event("submit",{bubbles:true,cancelable:true}))')
        assert len(pendientes)==1
        enviado=pendientes[0].request.post_data_json
        assert set(enviado)=={'descripcion','probabilidad','impacto','categorias','rol_privacidad','modelo','exigir_ia'}
        for clave in ['descripcion','probabilidad','impacto','categorias']: assert enviado[clave]==entrada[clave],clave
        page.screenshot(path=str(CAPTURAS/'despues_procesando_1440.png'),full_page=True)
        pendientes.pop().fulfill(status=200,json=respuesta)
        expect(page.locator('#resultado')).to_be_visible();expect(submit).to_be_enabled()
        expect(page.locator('#puntaje')).to_have_text(f"{respuesta['puntaje']}/25")
        assert page.locator('.matriz td').count()==25
        assert page.locator('#contenido-evidencia .evidencia-item').count()==sum(len(respuesta.get(k,[])) for k in ['referencias_iso','referencias_ley','referencias_rag','fuentes_rag'])
        page.locator('#alternar-evidencia').click();expect(page.locator('#contexto-evidencia')).not_to_be_visible()
        page.locator('#alternar-evidencia').click();expect(page.locator('#contexto-evidencia')).to_be_visible();expect(page.locator('#contexto-evidencia')).to_be_focused()
        if page.locator('#contenido-evidencia .evidencia-item').count():
            fuente=page.locator('#contenido-evidencia .evidencia-item').first
            fuente.locator('summary').click();expect(fuente.locator('p').first).to_be_visible()
        evidencia['controles'].append('Entrada del agente visible al abrir, evidencia vacía inicial, referencias exactas de la respuesta, exploración y ocultación del panel')
        expect(page.locator('.matriz td[aria-current=true]')).to_have_text(str(respuesta['puntaje']))
        page.screenshot(path=str(CAPTURAS/'despues_resultados_1440.png'))
        matriz=page.locator('#matriz-resultado').locator('..');matriz.locator('summary').first.click()
        expect(page.locator('.matriz')).to_be_visible();matriz.locator('summary').first.click()
        evidencia['controles'].append('Carga, contrato JSON, bloqueo de duplicados, respuesta y matriz de la evaluación')
        # Read protected document links through the existing API, without changing access rules.
        for selector in ['#referencias-iso a','#referencias-ley a','#fuentes-rag a']:
            enlaces=page.locator(selector)
            if enlaces.count():
                r=page.request.get(enlaces.first.get_attribute('href'));assert r.status==200,(selector,r.status)
        page.locator('#fuentes-rag').scroll_into_view_if_needed();page.screenshot(path=str(CAPTURAS/'despues_referencias_1440.png'))
        page.locator('#tab-historial').click()
        assert page.locator('#lista-historial tr').count()<=10
        if len(historial.json()['evaluaciones'])>10:
            page.locator('#historial-siguiente').click();expect(page.locator('#pagina-historial')).to_contain_text('Página 2')
            page.locator('#historial-anterior').click();expect(page.locator('#pagina-historial')).to_contain_text('Página 1')
        page.screenshot(path=str(CAPTURAS/'despues_historial_1440.png'))
        page.locator('#buscar-historial').fill(ident)
        expect(page.locator('#lista-historial tr')).to_have_count(1)
        page.locator('#lista-historial button').click()
        editar=page.get_by_role('button',name='Editar plan R-01',exact=True);expect(editar).to_be_visible()
        page.locator('#buscar-tratamiento').fill('sin-coincidencia-de-prueba');expect(page.locator('#tratamiento-conteo')).to_contain_text('Mostrando 0')
        page.locator('#buscar-tratamiento').fill('');editar.click();expect(page.locator('#dialogo-plan')).to_be_visible()
        page.locator('#agregar-actividad').click(); nueva=page.locator('.actividad-plan').last;nueva.locator('[data-campo=descripcion]').fill('Actividad temporal de validación de interfaz')
        nueva.get_by_role('button',name='Quitar actividad').click()
        page.locator('#plan-estado').select_option('verificado')
        # Check backend rejection without saving a historical plan.
        page.route('**/api/experimento/planes/*',lambda route: route.fulfill(status=400,json={'error':'Validación controlada: se requiere evidencia de verificación.'}) if route.request.method=='PUT' else route.continue_())
        page.locator('#guardar-plan').click();expect(page.locator('#error-plan')).to_contain_text('se requiere evidencia')
        expect(page.locator('#dialogo-plan')).to_be_visible()
        page.screenshot(path=str(CAPTURAS/'despues_editor_plan_1440.png'))
        page.keyboard.press('Escape'); expect(page.locator('#dialogo-plan')).not_to_be_visible();expect(editar).to_be_focused()
        evidencia['controles'].append('Historial real por ID, detalle, búsqueda del plan, editor, actividades, error PUT controlado y Escape; sin editar planes históricos')
        page.locator('#tab-documentacion').click();page.locator('#buscar-documentos').fill('PIMS-RIE')
        assert page.locator('.documento').count()>0
        page.screenshot(path=str(CAPTURAS/'despues_documentacion_1440.png'))
        page.locator('#buscar-documentos').fill('ningun-documento-coincide');expect(page.locator('#estado-documentos')).to_contain_text('Mostrando 0')
        page.locator('#buscar-documentos').fill('')
        page.locator('#tab-reportes').click()
        with page.expect_download() as descarga: page.locator('#exportar-reporte').click()
        assert Path(descarga.value.path()).read_text()==respuesta['reporte_texto']
        for formato in ['csv','txt','base']:
            enlace=page.locator(f'#exportaciones-guardadas a[href$="={formato}"]')
            with page.expect_download() as descarga: enlace.click()
            assert Path(descarga.value.path()).stat().st_size>0
        page.screenshot(path=str(CAPTURAS/'despues_reportes_1440.png'))
        reporte=browser.new_page(viewport={'width':1200,'height':1000});reporte.goto(args.url+page.locator('#imprimir-reporte').get_attribute('href'),wait_until='networkidle')
        expect(reporte.locator('h1')).to_contain_text('Informe de evaluación')
        reporte.pdf(path=str(SALIDA/'reporte_impreso.pdf'),format='A4',print_background=True)
        reporte.screenshot(path=str(CAPTURAS/'reporte_html_1440.png'))
        evidencia['controles'].append('Descargas TXT, CSV y original; reporte HTML real e impresión a PDF')
        for ancho in [390,768,1024,1440]:
            page.set_viewport_size({'width':ancho,'height':950})
            for tab in ['evaluacion','resultados','medidas','historial','documentacion','reportes']:
                if tab=='resultados':
                    page.locator('#tab-evaluacion').click();page.locator('#tab-resultados').click()
                else: page.locator('#tab-'+tab).click()
                dimensiones=page.evaluate('({ventana:innerWidth,contenido:document.documentElement.scrollWidth})')
                assert dimensiones['ventana']>=dimensiones['contenido'],(tab,dimensiones)
                if ancho==390:
                    assert page.locator('#tab-evaluacion' if tab=='resultados' else f'#tab-{tab}').evaluate("e=>{const r=e.getBoundingClientRect(),p=e.parentElement.getBoundingClientRect();return r.left>=p.left-1&&r.right<=p.right+1}")
                evidencia['responsive'].append(dict(vista=tab,**dimensiones))
                contraste=page.evaluate(CONTRASTE); evidencia['contraste'].append(dict(vista=tab,ancho=ancho,**contraste))
                if ancho in [390,768] and tab in ['evaluacion','resultados','medidas']:
                    page.evaluate('window.scrollTo(0,0)')
                    page.screenshot(path=str(CAPTURAS/f'despues_{tab}_{ancho}.png'),full_page=tab in ['panel','evaluacion'])
            page.locator('#tab-medidas').click();editar.click()
            assert page.locator('#dialogo-plan').evaluate('(e)=>e.scrollWidth<=e.clientWidth')
            page.keyboard.press('Escape')
        reporte.set_viewport_size({'width':390,'height':950});assert reporte.evaluate('document.documentElement.scrollWidth<=innerWidth')
        # Failure and empty states are deliberately simulated; never displayed as real data.
        errorpage=browser.new_page();errorpage.on('pageerror',lambda e:evidencia['errores_js'].append(str(e)))
        errorpage.route('**/api/documentos',lambda r:r.fulfill(status=401,json={'error':'Acceso documental no autorizado.'}))
        errorpage.route('**/api/experimento/evaluaciones',lambda r:r.fulfill(status=503,json={'error':'Base no disponible: prueba de interfaz.'}))
        errorpage.goto(args.url,wait_until='networkidle');expect(errorpage.locator('#total-evaluaciones')).to_have_text('—');expect(errorpage.locator('#total-documentos')).to_have_text('—')
        errorpage.locator('#tab-evaluacion').click();errorpage.locator('#descripcion').fill('Escenario académico para comprobar errores y recuperación visual.')
        errorpage.route('**/api/evaluar',lambda r:r.fulfill(status=503,json={'error':'Ollama no disponible: prueba de interfaz.','codigo':'ia_no_disponible'}))
        errorpage.locator('#formRiesgo button[type=submit]').click();expect(errorpage.locator('#error')).to_contain_text('Ollama no disponible');expect(errorpage.locator('#formRiesgo button[type=submit]')).to_be_enabled()
        errorpage.unroute('**/api/evaluar');enEspera=[];errorpage.route('**/api/evaluar',lambda r:enEspera.append(r))
        errorpage.locator('#formRiesgo button[type=submit]').click();errorpage.locator('#cancelar-analisis').click();expect(errorpage.locator('#error')).to_contain_text('servidor puede seguir procesando')
        errorpage.locator('#tab-evaluacion').click();errorpage.screenshot(path=str(CAPTURAS/'despues_error_1440.png'))
        evidencia['controles'].append('Estados controlados 401/503, cancelación, recuperación del botón y colecciones sin datos ficticios')
        assert not evidencia['errores_js'],evidencia['errores_js']
        fallos=[x for x in evidencia['contraste'] if x['errores']]
        evidencia['contraste_correcto']=not fallos
        (SALIDA/'visual.json').write_text(json.dumps(evidencia,ensure_ascii=False,indent=2))
        print(json.dumps(dict(errores_js=evidencia['errores_js'],responsive=len(evidencia['responsive']),contraste_fallos=fallos,controles=evidencia['controles']),ensure_ascii=False,indent=2))
        browser.close()
        assert not fallos,'Contrastes pendientes: ver datos/redisenio_ui/visual.json'

if __name__=='__main__':main()
