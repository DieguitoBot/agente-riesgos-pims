const form = document.getElementById("formRiesgo");
const resultado = document.getElementById("resultado");
let ultimoResultado = null;
let controladorEvaluacion = null;
const errorBox = document.getElementById("error");

function listaSeleccionada() {
    return [...document.querySelectorAll('fieldset input[type="checkbox"]:checked')]
        .map(item => item.value);
}

function llenarLista(id, elementos) {
    const lista = document.getElementById(id);
    lista.innerHTML = "";

    elementos.forEach(texto => {
        const li = document.createElement("li");
        li.textContent = texto;
        lista.appendChild(li);
    });
}

form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (controladorEvaluacion) return;

    ultimoResultado = null;
    reiniciarResumen();
    cambiarPestana("evaluacion");
    document.getElementById("exportar-reporte").disabled = true;
    document.getElementById("imprimir-reporte").hidden = true;
    resultado.classList.add("oculto");
    errorBox.classList.add("oculto");

    const boton = form.querySelector('button[type="submit"]');
    const cancelar = document.getElementById("cancelar-analisis");
    boton.disabled = true;
    boton.textContent = "Analizando…";
    form.setAttribute("aria-busy", "true");
    document.getElementById("resumen-estado").textContent = "Procesando";
    cancelar.hidden = false;
    controladorEvaluacion = new AbortController();
    const progreso = document.getElementById("progreso-analisis");
    const inicio = Date.now();
    progreso.textContent = "Procesando con IA local y recuperación documental. La solicitud puede tardar varios minutos; las fuentes disponibles se mostrarán al recibir la respuesta.";
    const tiempo = document.getElementById("tiempo-espera");
    tiempo.hidden = false;
    tiempo.textContent = "Tiempo de espera: 0 s";
    const temporizador = setInterval(() => {
        tiempo.textContent = `Tiempo de espera: ${Math.floor((Date.now() - inicio) / 1000)} s · Puedes consultar las otras secciones.`;
    }, 1000);

    document.getElementById("modelo").disabled = true;
    const datos = {
        descripcion: document.getElementById("descripcion").value,
        probabilidad: Number(document.getElementById("probabilidad").value),
        impacto: Number(document.getElementById("impacto").value),
        categorias: listaSeleccionada(),
        rol_privacidad: document.getElementById("rol_privacidad").value,
        modelo: document.getElementById("modelo").value || null,
        exigir_ia: true
    };

    try {
        const respuesta = await fetch("/api/evaluar", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(datos),
            signal: controladorEvaluacion.signal
        });

        const contenido = await respuesta.json();

        if (!respuesta.ok) {
            throw new Error((contenido.error || "No se pudo realizar la evaluación.") +
                (contenido.codigo === "ia_no_disponible" ? " No se generó un reporte de IA. Comprueba Ollama, selecciona otro modelo instalado o vuelve a evaluar." : ""));
        }

        presentarResultado(contenido);
        await cargarHistorial();

    } catch (error) {
        const cancelado = error.name === "AbortError";
        document.getElementById("resumen-estado").textContent = cancelado ? "Cancelado" : "Sin resultado";
        cambiarPestana("evaluacion", true);
        errorBox.textContent = cancelado ? "Se canceló la espera en este navegador. El servidor puede seguir procesando y guardar la evaluación; revisa el historial antes de reintentar." : error.message;
        errorBox.classList.remove("oculto");
        actualizarEvidencia(null);
    } finally {
        clearInterval(temporizador);
        controladorEvaluacion = null;
        form.setAttribute("aria-busy", "false");
        cancelar.hidden = true;
        progreso.textContent = "";
        tiempo.hidden = true;
        tiempo.textContent = "";
        boton.disabled = false;
        document.getElementById("modelo").disabled = false;
        boton.textContent = "Iniciar análisis de riesgos";
    }
});

document.getElementById("cancelar-analisis").addEventListener("click", () => {
    if (controladorEvaluacion) controladorEvaluacion.abort();
});


function parrafo(contenedor, texto) {
    const p = document.createElement("p");
    p.textContent = texto;
    contenedor.appendChild(p);
}

function mostrarTarjetas(id, elementos, vacio, renderizar) {
    const contenedor = document.getElementById(id);
    contenedor.replaceChildren();
    if (!elementos.length) parrafo(contenedor, vacio);
    elementos.forEach(item => {
        const tarjeta = document.createElement("article");
        tarjeta.className = "detalle-riesgo";
        renderizar(tarjeta, item);
        contenedor.appendChild(tarjeta);
    });
}

function mostrarComplemento(contenido) {
    document.getElementById("estado-rag").textContent = contenido.estado_rag || "Estado de recuperación no informado.";
    mostrarTarjetas("aplicaciones-rag", contenido.referencias_rag || [],
        "El modelo no vinculó medidas con citas RAG verificables en esta evaluación.", (tarjeta, ref) => {
            parrafo(tarjeta, `Categoría: ${ref.codigo_documental ? "Implementación PIMS" : ref.categoria || "No declarada"}`);
            parrafo(tarjeta, `${ref.fuente_id} · ${ref.riesgo}`);
            parrafo(tarjeta, `Hecho: ${ref.evidencia}`);
            parrafo(tarjeta, `Cita: “${ref.cita}”`);
            parrafo(tarjeta, `Aplicación propuesta: ${ref.aplicacion}`);
            parrafo(tarjeta, `${ref.archivo} · Página: ${ref.pagina ?? "No aplica"} · ${ref.estado}`);
            mostrarProcedenciaPims(tarjeta, ref);
        });
    mostrarTarjetas("fuentes-rag", contenido.fuentes_rag || [],
        "Esta evaluación no incluye fuentes recuperadas por RAG.", (tarjeta, fuente) => {
            parrafo(tarjeta, `Categoría: ${fuente.codigo_documental ? "Implementación PIMS" : fuente.categoria || "No declarada"}`);
            parrafo(tarjeta, `${fuente.id || ""} · ${fuente.archivo || "Documento sin nombre"}`);
            if (fuente.estado_ocr) parrafo(tarjeta, `OCR: ${fuente.estado_ocr}. ${fuente.correccion_ocr || ""}`);
            if (fuente.texto) {
                const detalle = document.createElement("details");
                const titulo = document.createElement("summary");
                titulo.textContent = "Leer fragmento recuperado";
                detalle.appendChild(titulo);
                parrafo(detalle, fuente.texto);
                tarjeta.appendChild(detalle);
            }
            parrafo(tarjeta, `Página: ${fuente.pagina ?? "No indicada"} · Fragmento: ${fuente.fragmento ?? "No indicado"}`);
            mostrarProcedenciaPims(tarjeta, fuente);
        });

    const ia = contenido.valoracion_ia;
    const valorada = ia && ia.puntaje !== null;
    document.getElementById("valoracion-ia").textContent = valorada
        ? `Probabilidad ${ia.probabilidad}/5 · Impacto ${ia.impacto}/5 · ${ia.puntaje}/25 · Nivel ${ia.nivel}`
        : (ia ? "Información insuficiente para proponer cifras." :
            (contenido.formato_ia === "breve" ? "Informe breve de IA sin valoración numérica." : "Opinión IA no disponible en modo básico."));
    document.getElementById("comparacion-ia").textContent = valorada
        ? (ia.coincide_con_usuario ? "La IA coincide con tu valoración."
            : `La IA propone una valoración diferente. Diferencia de puntaje: ${ia.diferencia_puntaje > 0 ? "+" : ""}${ia.diferencia_puntaje}. Tu valoración se conserva.`)
        : "";
    llenarLista("motivos-ia", ia ? [
        `Probabilidad: ${ia.justificacion_probabilidad}`, `Impacto: ${ia.justificacion_impacto}`
    ] : []);
    document.getElementById("confianza-ia").textContent = ia
        ? `Confianza declarada por el modelo: ${ia.confianza}. Estimación orientativa para revisión humana.` : "";
    llenarLista("datos-faltantes", ia ? (ia.datos_faltantes.length ? ia.datos_faltantes : ["El modelo no indicó datos adicionales."]) : [contenido.formato_ia === "breve" ? "Reintenta el análisis detallado para obtener cifras y referencias verificadas." : "Se requiere una respuesta válida de Ollama."]);
    mostrarTarjetas("indicadores", contenido.indicadores_riesgo || [],
        "No hay indicadores específicos sustentados en este análisis.", (tarjeta, item) => {
            parrafo(tarjeta, `${item.indicador} · ${item.riesgo}`);
            parrafo(tarjeta, `Indicio del escenario: “${item.evidencia}”`);
            parrafo(tarjeta, `Cálculo: ${item.formula}`);
            parrafo(tarjeta, `Fuente: ${item.fuente_datos} · Frecuencia propuesta: ${item.frecuencia}`);
            parrafo(tarjeta, `Umbral propuesto: ${item.umbral_propuesto} · Valor actual: pendiente de medición`);
        });
    mostrarTarjetas("referencias-iso", contenido.referencias_iso || [],
        "No se establecieron relaciones sustentadas con el catálogo. Esto no acredita cumplimiento.", (tarjeta, item) => {
            parrafo(tarjeta, `${item.codigo} · ${item.nombre} · Guía ${item.guia}`);
            parrafo(tarjeta, `Riesgo: ${item.riesgo} · ${item.estado}`);
            parrafo(tarjeta, `Indicio del escenario: “${item.evidencia}”`);
            parrafo(tarjeta, item.motivo);
            if (item.cita_normativa) parrafo(tarjeta, `Cita del documento: “${item.cita_normativa}”`);
            if (item.archivo) parrafo(tarjeta, `Fuente: ${item.archivo} · página OCR ${item.pagina} · línea ${item.linea}`);
            parrafo(tarjeta, `Por verificar: ${item.evidencia_requerida}`);
            parrafo(tarjeta, `Rol: ${item.rol} · ${item.aplicabilidad}`);
            if (item.decision_soa) {
                parrafo(tarjeta, `SoA ${item.version_soa}: ${item.decision_soa}. Implementación: ${item.estado_implementacion}`);
                parrafo(tarjeta, `Justificación documental: ${item.justificacion_soa}`);
            }
            const enlace = document.createElement("a");
            enlace.href = item.fuente;
            enlace.textContent = "Ver fuente almacenada en PostgreSQL";
            enlace.target = "_blank";
            enlace.rel = "noopener noreferrer";
            tarjeta.appendChild(enlace);
        });
    document.getElementById("fuente-legal").textContent = contenido.documentacion_ley
        ? `Documento legal: ${contenido.documentacion_ley.estado}. ${contenido.documentacion_ley.mensaje}` : "";
    mostrarTarjetas("referencias-ley", contenido.referencias_ley || [],
        "No se establecieron relaciones legales con sustento documental en este análisis.", (tarjeta, item) => {
            parrafo(tarjeta, `Artículo ${item.articulo} · ${item.titulo}`);
            parrafo(tarjeta, `Riesgo: ${item.riesgo} · ${item.estado}`);
            parrafo(tarjeta, `Hecho: “${item.evidencia}”`);
            parrafo(tarjeta, item.motivo);
            parrafo(tarjeta, `Cita: “${item.cita_normativa}”`);
            parrafo(tarjeta, `Por verificar: ${item.evidencia_requerida}`);
            parrafo(tarjeta, `${item.archivo} · línea ${item.linea}`);
            const enlace = document.createElement("a");
            enlace.href = item.fuente;
            enlace.textContent = "Ver artículo utilizado";
            enlace.target = "_blank";
            enlace.rel = "noopener noreferrer";
            tarjeta.appendChild(enlace);
        });
    llenarLista("avisos-revision", contenido.avisos_revision || []);
}

function mostrarProcedenciaPims(tarjeta, fuente) {
    if (!fuente.codigo_documental) return;
    parrafo(tarjeta, `${fuente.codigo_documental} · Versión ${fuente.version} · ${fuente.localizador}`);
    parrafo(tarjeta, `SIMULACIÓN ACADÉMICA · ${fuente.aprobacion}`);
    const procedencia = document.createElement("details");
    const titulo = document.createElement("summary");
    titulo.textContent = "Identidad y cotejo documental";
    procedencia.appendChild(titulo);
    parrafo(procedencia, `SHA256: ${fuente.sha256}`);
    tarjeta.appendChild(procedencia);
    if (/^[a-f0-9]{64}$/.test(fuente.sha256) && Number.isInteger(fuente.fragmento)) {
        const enlace = document.createElement("a");
        enlace.href = `/api/fuente-rag/${fuente.sha256}/${fuente.fragmento}`;
        enlace.target = "_blank";
        enlace.rel = "noopener";
        enlace.textContent = "Cotejar fragmento en PostgreSQL";
        tarjeta.appendChild(enlace);
    }
}


document.getElementById("exportar-reporte").addEventListener("click", () => {
    if (!ultimoResultado) return;
    const r = ultimoResultado;
    const texto = r.reporte_texto;
    const url = URL.createObjectURL(new Blob([texto], {type: "text/plain;charset=utf-8"}));
    const enlace = document.createElement("a");
    enlace.href = url;
    enlace.download = "reporte-riesgos-privacidad.txt";
    enlace.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
});


async function comprobarOllama() {
    const estado = document.getElementById("estado-ollama");
    const boton = document.getElementById("comprobar-ollama");
    boton.disabled = true;
    estado.textContent = "Comprobando conexión con Ollama…";
    const resumenServicio = document.getElementById("servicio-resumen");
    resumenServicio.textContent = "Comprobando servicio…";
    resumenServicio.dataset.estado = "pendiente";
    try {
        const respuesta = await fetch("/api/status");
        if (!respuesta.ok) throw new Error(`El servidor respondió HTTP ${respuesta.status}.`);
        const datos = await respuesta.json();
        const selector = document.getElementById("modelo");
        const seleccionado = selector.value;
        selector.replaceChildren();
        const modelos = [...new Set([datos.modelo, ...(datos.modelos_instalados || [])])].filter(Boolean);
        modelos.forEach(modelo => {
            const opcion = document.createElement("option");
            opcion.value = modelo;
            opcion.textContent = modelo;
            selector.appendChild(opcion);
        });
        selector.value = modelos.includes(seleccionado) ? seleccionado : datos.modelo;
        estado.textContent = `${datos.mensaje} Modelo configurado: ${datos.modelo}.`;
        resumenServicio.textContent = datos.ollama ? "● Ollama disponible" : "● Revisar Ollama";
        resumenServicio.dataset.estado = datos.ollama ? "activo" : "error";
        if (datos.ollama) {
            estado.textContent += ` Tiempo de espera: ${datos.timeout_segundos || "según configuración"} segundos. Servicio disponible; la generación se comprueba al evaluar.`;
        } else if (datos.servicio_disponible) {
            estado.textContent += ` Modelos instalados: ${(datos.modelos_instalados || []).join(", ") || "ninguno"}.`;
        }
    } catch (error) {
        estado.textContent = `No se pudo comprobar el estado: ${error.message}`;
        resumenServicio.textContent = "● Servicio sin verificar";
        resumenServicio.dataset.estado = "error";
    } finally {
        boton.disabled = false;
    }
}
document.getElementById("comprobar-ollama").addEventListener("click", comprobarOllama);
comprobarOllama();


// Navegación accesible con teclado y paneles independientes.
function cambiarPestana(nombre, enfocar = false) {
    const secciones = {
        evaluacion: ["Agente de Riesgos", "Evaluación inteligente de riesgos de privacidad, con sustento documental."],
        resultados: ["Respuesta del agente", "Explora los riesgos identificados, su justificación y la evidencia disponible."],
        medidas: ["Planes de tratamiento", "Organiza acciones, responsables y evidencias por riesgo."],
        historial: ["Historial de evaluaciones", "Recupera un análisis y continúa su seguimiento."],
        documentacion: ["Documentación PIMS", "Consulta el inventario de fuentes documentales disponibles."],
        reportes: ["Reportes y exportaciones", "Conserva el análisis y el seguimiento en el formato que necesitas."]
    };
    if (!secciones[nombre]) return;
    document.getElementById("titulo-seccion").textContent = secciones[nombre][0];
    document.getElementById("ruta-seccion").textContent = secciones[nombre][0];
    document.getElementById("descripcion-seccion").textContent = secciones[nombre][1];
    const ruta = nombre === "resultados" ? "evaluacion" : nombre;
    document.getElementById("contenido-principal").dataset.vista = nombre;
    document.getElementById("entrada-agente").hidden = nombre === "resultados";
    document.getElementById("vista-resultados").hidden = nombre !== "resultados";
    const anterior = document.querySelector('[role="tab"][aria-selected="true"]')?.id.replace("tab-", "");
    if (anterior !== nombre) posicionesSecciones.set(anterior, window.scrollY);
    document.querySelectorAll('[role="tab"]').forEach(tab => {
        const activo = tab.id === `tab-${ruta}`;
        tab.setAttribute("aria-selected", String(activo));
        tab.tabIndex = activo ? 0 : -1;
        document.getElementById(tab.getAttribute("aria-controls")).hidden = !activo;
        if (activo && enfocar) tab.focus({preventScroll: true});
    });
    asegurarNavegacionVisible();
    actualizarVisibilidadEvidencia();
    if (nombre === "resultados") {
        document.getElementById("vista-resultados").focus({preventScroll: true});
        window.scrollTo({top: 0, behavior: "instant"});
    } else if (anterior !== nombre) window.scrollTo({top: posicionesSecciones.get(nombre) || 0, behavior: "instant"});
}
const posicionesSecciones = new Map();
const pestanas = [...document.querySelectorAll('[role="tab"]')];
pestanas.forEach((tab, indice) => {
    tab.addEventListener("click", () => cambiarPestana(tab.id.replace("tab-", "")));
    tab.addEventListener("keydown", evento => {
        let siguiente;
        if (["ArrowRight", "ArrowDown"].includes(evento.key)) siguiente = (indice + 1) % pestanas.length;
        if (["ArrowLeft", "ArrowUp"].includes(evento.key)) siguiente = (indice + pestanas.length - 1) % pestanas.length;
        if (evento.key === "Home") siguiente = 0;
        if (evento.key === "End") siguiente = pestanas.length - 1;
        if (siguiente === undefined) return;
        evento.preventDefault();
        cambiarPestana(pestanas[siguiente].id.replace("tab-", ""), true);
    });
});
document.querySelectorAll("[data-ir-evaluacion]").forEach(boton => {
    boton.addEventListener("click", () => {
        cambiarPestana("evaluacion");
        document.getElementById("descripcion").focus();
    });
});

function reiniciarResumen() {
    reiniciarGestion();
    document.getElementById("tab-resultados").disabled = true;
    actualizarEvidencia(null, true);
    document.getElementById("resumen-estado").textContent = "Analizando…";
    document.getElementById("resumen-nivel").textContent = "—";
    delete document.getElementById("resumen-nivel").closest(".indicador").dataset.riesgo;
    actualizarExportaciones();
    document.getElementById("resumen-puntaje").textContent = "Matriz: probabilidad × impacto";
    document.getElementById("resumen-riesgos").textContent = "—";
    document.getElementById("resumen-medidas").textContent = "—";
    document.getElementById("vacio-resultados").hidden = false;
    document.getElementById("vacio-medidas").hidden = false;
    document.getElementById("contenido-medidas").classList.add("oculto");
}

function actualizarResumen(contenido) {
    document.getElementById("resumen-estado").textContent = "Completado";
    document.getElementById("tab-resultados").disabled = false;
    document.getElementById("resumen-nivel").textContent = contenido.nivel;
    document.getElementById("resumen-nivel").closest(".indicador").dataset.riesgo = contenido.nivel;
    document.getElementById("resumen-puntaje").textContent = `${contenido.puntaje} de 25 · Tu valoración`;
    document.getElementById("resumen-riesgos").textContent = contenido.analisis_ia.riesgos_identificados.length;
    document.getElementById("resumen-medidas").textContent = contenido.recomendaciones.length;
    document.getElementById("vacio-resultados").hidden = true;
    document.getElementById("vacio-medidas").hidden = true;
    document.getElementById("contenido-medidas").classList.remove("oculto");
    document.getElementById("buscar-tratamiento").value = "";
    mostrarTratamiento();
}

function mostrarTratamiento() {
    const riesgos = ultimoResultado?.analisis_ia?.riesgos_identificados || [];
    const consulta = document.getElementById("buscar-tratamiento").value.trim().toLocaleLowerCase("es");
    const cuerpo = document.getElementById("medidas-por-riesgo");
    cuerpo.replaceChildren();
    let visibles = 0;
    riesgos.forEach((item, indice) => {
        const codigo = `R-${String(indice + 1).padStart(2, "0")}`;
        const planGuardado = evaluacionActual?.id === ultimoResultado?.experimento_id
            ? evaluacionActual.planes.find(p => p.codigo === codigo) : null;
        if (![codigo, item.riesgo, planGuardado?.medida || item.medida_concreta,
            planGuardado?.verificacion || item.verificacion, planGuardado?.responsable,
            planGuardado?.area, item.prioridad]
            .some(valor => String(valor || "").toLocaleLowerCase("es").includes(consulta))) return;
        visibles++;
        const fila = document.createElement("tr");
        fila.setAttribute("role", "row");
        const riesgo = document.createElement("th");
        riesgo.scope = "row";
        riesgo.dataset.label = "Riesgo y prioridad";
        riesgo.setAttribute("role", "rowheader");
        const etiquetas = document.createElement("div");
        etiquetas.className = "tratamiento-etiquetas";
        const id = document.createElement("span");
        id.className = "tratamiento-codigo";
        id.textContent = codigo;
        const prioridad = document.createElement("span");
        prioridad.className = "tratamiento-prioridad";
        const nivel = String(item.prioridad || "").toLocaleLowerCase("es");
        if (["alta", "media", "baja"].includes(nivel)) prioridad.dataset.nivel = nivel;
        prioridad.textContent = `Prioridad ${item.prioridad || "por definir"}`;
        etiquetas.append(id, prioridad);
        const nombre = document.createElement("p");
        nombre.className = "tratamiento-riesgo";
        nombre.textContent = item.riesgo;
        riesgo.append(etiquetas, nombre);
        if (item.evidencia) {
            const contexto = document.createElement("details");
            contexto.className = "tratamiento-contexto";
            const titulo = document.createElement("summary");
            titulo.textContent = "Ver hecho del escenario";
            contexto.appendChild(titulo);
            parrafo(contexto, item.evidencia);
            riesgo.appendChild(contexto);
        }
        fila.appendChild(riesgo);
        for (const [titulo, texto] of [
            ["Medida propuesta", item.medida_concreta || "Pendiente de definir"],
            ["Cómo verificar", item.verificacion || "Pendiente de definir"]
        ]) {
            const celda = document.createElement("td");
            celda.dataset.label = titulo;
            celda.setAttribute("role", "cell");
            parrafo(celda, texto);
            fila.appendChild(celda);
        }
        const seguimiento = document.createElement("td");
        seguimiento.dataset.label = "Seguimiento";
        seguimiento.setAttribute("role", "cell");
        const estado = document.createElement("span");
        estado.className = "tratamiento-estado";
        estado.textContent = item.medida_concreta ? "Por revisar" : "Sin propuesta específica";
        seguimiento.appendChild(estado);
        const residual = document.createElement("p");
        residual.className = "tratamiento-residual";
        residual.textContent = "Riesgo residual: pendiente de reevaluación.";
        seguimiento.appendChild(residual);
        fila.appendChild(seguimiento);
        cuerpo.appendChild(fila);
    });
    if (!visibles) {
        const fila = document.createElement("tr");
        fila.setAttribute("role", "row");
        const celda = document.createElement("td");
        celda.setAttribute("role", "cell");
        celda.colSpan = 4;
        celda.className = "tratamiento-sin-resultados";
        celda.textContent = riesgos.length ? "No hay propuestas que coincidan con la búsqueda."
            : "No se identificaron riesgos para desglosar. Revisa las recomendaciones generales.";
        fila.appendChild(celda);
        cuerpo.appendChild(fila);
    }
    document.getElementById("tratamiento-conteo").textContent = `Mostrando ${visibles} de ${riesgos.length} riesgos.`;
    enriquecerPlanes();
}
document.getElementById("buscar-tratamiento").addEventListener("input", mostrarTratamiento);

function presentarResultado(contenido) {
    const ficha = document.getElementById("ficha-reporte");
    ficha.replaceChildren();
    for (const texto of [contenido.version_reporte || "Reporte histórico", `Evaluación: ${contenido.evaluacion_id || contenido.experimento_id || "No informada"}`,
        `Fecha UTC: ${contenido.fecha_evaluacion || "Consultar historial"}`, `Estado: ${{requiere_revision_por_alertas:"Requiere revisión por alertas",pendiente_de_revision:"Pendiente de revisión humana",sin_analisis_ia:"Sin análisis de IA"}[contenido.estado_revision] || "Pendiente de revisión"}`]) parrafo(ficha, texto);
    const imprimir = document.getElementById("imprimir-reporte");
    imprimir.hidden = !contenido.experimento_id;
    if (contenido.experimento_id) imprimir.href = `/api/experimento/evaluaciones/${encodeURIComponent(contenido.experimento_id)}/reporte?formato=html`;
    resultado.dataset.nivel = contenido.nivel;
    document.getElementById("resultado-escenario").textContent = contenido.descripcion || "Descripción no informada en este reporte.";
    mostrarMatriz(contenido.probabilidad, contenido.impacto);
    actualizarVistaPrevia();
    document.getElementById("nivel").textContent = `Nivel ${contenido.nivel}`;
    document.getElementById("puntaje").textContent = `${contenido.puntaje}/25`;
    document.getElementById("justificacion").textContent = contenido.justificacion;
    document.getElementById("modo").textContent = contenido.llm_disponible
        ? `Reporte generado con IA: ${contenido.modelo}`
        : "Modo: Análisis local básico";
    document.getElementById("mensaje").textContent = contenido.mensaje;

    mostrarTarjetas("riesgos", contenido.analisis_ia.riesgos_identificados,
        "No se identificaron riesgos con la información disponible.", (tarjeta, item) => {
            parrafo(tarjeta, item.riesgo);
            parrafo(tarjeta, item.explicacion);
            for (const [campo, titulo] of Object.entries({evidencia: "Hecho del escenario",
                amenaza: "Amenaza", vulnerabilidad: "Vulnerabilidad", dano_personas: "Daño posible a las personas",
                medida_concreta: "Medida propuesta", verificacion: "Cómo verificar la medida", prioridad: "Prioridad propuesta"})) {
                if (item[campo]) parrafo(tarjeta, `${titulo}: ${item[campo]}`);
            }
        });
    llenarLista("consecuencias", contenido.analisis_ia.consecuencias.length
        ? contenido.analisis_ia.consecuencias : ["Consulta las consecuencias descritas en la justificación del informe breve."]);
    llenarLista("recomendaciones", contenido.recomendaciones);
    llenarLista("recomendaciones-respuesta", contenido.recomendaciones);

    mostrarComplemento(contenido);
    ultimoResultado = contenido;
    actualizarEvidencia(contenido);
    document.getElementById("exportar-reporte").disabled = false;
    const doc = contenido.documentacion_iso;
    document.getElementById("fuente-documental").textContent = doc
        ? `Documento ISO: ${doc.estado}. Secciones recuperadas: ${doc.secciones.map(s => s.seccion).join(", ") || "ninguna"}. ${doc.mensaje}` : "";
    resultado.classList.remove("oculto");
    actualizarResumen(contenido);
    actualizarExportaciones();
    posicionesSecciones.delete("resultados");
    cambiarPestana("resultados", true);
    if (contenido.modo === "demostracion") {
        document.getElementById("modo").textContent = "Demostración ficticia · sin IA ni referencias normativas";
        document.getElementById("resumen-estado").textContent = "Demostración";
    }
    void cargarEvaluacionActual(contenido.experimento_id);
}


// Presentation-only projection of skills.evaluacion_riesgo._nivel_riesgo.
// Bands: 1–5, 6–11, 12–19, 20–25. This never replaces the server response.
function nivelVisual(puntaje) {
    return puntaje >= 20 ? "Crítico" : puntaje >= 12 ? "Alto" : puntaje >= 6 ? "Medio" : "Bajo";
}
function actualizarVistaPrevia() {
    const p = Number(document.getElementById("probabilidad").value);
    const i = Number(document.getElementById("impacto").value);
    const probabilidades = ["", "Muy baja: ocurrencia excepcional.", "Baja: poco probable en el contexto descrito.", "Media: ocurrencia posible.", "Alta: ocurrencia probable.", "Muy alta: ocurrencia muy probable o frecuente."];
    const impactos = ["", "Muy bajo: consecuencias limitadas para las personas.", "Bajo: perjuicio menor y acotado.", "Medio: perjuicio relevante para las personas.", "Alto: consecuencias graves para las personas.", "Muy alto: consecuencias de máxima gravedad."];
    document.getElementById("ayuda-probabilidad").textContent = probabilidades[p];
    document.getElementById("ayuda-impacto").textContent = impactos[i];
    document.getElementById("calculo-previo").textContent = `${p} × ${i} = ${p * i}/25`;
    const badge = document.getElementById("nivel-previo");
    badge.dataset.riesgo = nivelVisual(p * i);
    badge.textContent = `${nivelVisual(p * i).toLocaleUpperCase("es")} · ${p * i}/25`;
}
for (const id of ["probabilidad", "impacto"]) document.getElementById(id).addEventListener("change", actualizarVistaPrevia);
actualizarVistaPrevia();

function mostrarMatriz(probabilidad, impacto) {
    const contenedor = document.getElementById("matriz-resultado");
    contenedor.replaceChildren();
    if (![probabilidad, impacto].every(n => Number.isInteger(n) && n >= 1 && n <= 5)) return;
    const intro = document.createElement("div");
    const h = document.createElement("h3"); h.textContent = "Matriz de la evaluación"; intro.appendChild(h);
    parrafo(intro, `Probabilidad ${probabilidad}/5 · Impacto ${impacto}/5. La celda con borde corresponde a tu valoración.`);
    const leyenda = document.createElement("div"); leyenda.className = "leyenda-riesgos";
    for (const [nivel, banda] of [["Bajo", "1–5"], ["Medio", "6–11"], ["Alto", "12–19"], ["Crítico", "20–25"]]) {
        const etiqueta = document.createElement("span"); etiqueta.dataset.riesgo = nivel; etiqueta.textContent = `${nivel} ${banda}`; leyenda.appendChild(etiqueta);
    }
    intro.appendChild(leyenda); contenedor.appendChild(intro);
    const tabla = document.createElement("table"); tabla.className = "matriz";
    const caption = document.createElement("caption"); caption.textContent = "Probabilidad ↑ · Impacto → · Puntaje P × I"; tabla.appendChild(caption);
    const head = document.createElement("thead"); const cabecera = document.createElement("tr");
    for (const texto of ["P / I", 1, 2, 3, 4, 5]) { const th = document.createElement("th"); th.scope = "col"; th.textContent = texto; cabecera.appendChild(th); }
    head.appendChild(cabecera); tabla.appendChild(head);
    const cuerpo = document.createElement("tbody");
    for (let p = 5; p >= 1; p--) {
        const fila = document.createElement("tr"); const th = document.createElement("th"); th.scope = "row"; th.textContent = p; fila.appendChild(th);
        for (let i = 1; i <= 5; i++) {
            const celda = document.createElement("td"); const nivel = nivelVisual(p * i);
            celda.dataset.riesgo = nivel; celda.textContent = p * i;
            celda.setAttribute("aria-label", `Probabilidad ${p}, impacto ${i}: ${nivel}, ${p * i}/25`);
            celda.title = `P ${p} × I ${i} · ${nivel} · ${p * i}/25`;
            if (p === probabilidad && i === impacto) celda.setAttribute("aria-current", "true");
            fila.appendChild(celda);
        }
        cuerpo.appendChild(fila);
    }
    tabla.appendChild(cuerpo); contenedor.appendChild(tabla);
}

document.getElementById("alternar-sidebar").addEventListener("click", evento => {
    const colapsada = document.body.classList.toggle("sidebar-colapsada");
    evento.currentTarget.setAttribute("aria-expanded", String(!colapsada));
    evento.currentTarget.setAttribute("aria-label", colapsada ? "Expandir navegación" : "Colapsar navegación");
    evento.currentTarget.firstChild.textContent = colapsada ? "› " : "‹ ";
});
document.querySelectorAll("[data-ir-historial]").forEach(b => b.addEventListener("click", () => cambiarPestana("historial", true)));

function actualizarExportaciones() {
    const contenedor = document.getElementById("exportaciones-guardadas"); contenedor.replaceChildren();
    const id = ultimoResultado?.experimento_id;
    document.getElementById("estado-reportes").textContent = ultimoResultado
        ? `Evaluación seleccionada: ${id || ultimoResultado.evaluacion_id || "sin identificador persistido"}. ${ultimoResultado.nivel} · ${ultimoResultado.puntaje}/25.`
        : "Todavía no hay una evaluación seleccionada.";
    if (!id) return;
    for (const [formato, titulo] of [["csv", "Tabla de tratamiento · CSV"], ["txt", "Análisis con plan · TXT"], ["base", "Reporte original · TXT"]]) {
        const a = document.createElement("a"); a.className = "enlace-boton secundario";
        a.href = `/api/experimento/evaluaciones/${encodeURIComponent(id)}/reporte?formato=${formato}`;
        a.textContent = titulo; contenedor.appendChild(a);
    }
}
let documentosDisponibles = [];
async function cargarDocumentos() {
    const estado = document.getElementById("estado-documentos");
    const boton = document.getElementById("recargar-documentos"); boton.disabled = true;
    estado.textContent = "Consultando el inventario documental…";
    document.getElementById("lista-documentos").setAttribute("aria-busy", "true");
    try {
        const respuesta = await fetch("/api/documentos");
        const datos = await respuesta.json();
        if (!respuesta.ok) throw new Error(datos.error || `No se pudo consultar el inventario (HTTP ${respuesta.status}).`);
        documentosDisponibles = datos.documentos || [];
        document.getElementById("total-documentos").textContent = documentosDisponibles.length;
        document.getElementById("alcance-documentos").textContent = "Fuentes del inventario disponible";
        document.getElementById("estado-base").textContent = "Disponible";
        document.getElementById("detalle-base").textContent = "Inventario consultado en PostgreSQL";
        renderizarDocumentos();
    } catch (error) {
        estado.textContent = error.message;
        documentosDisponibles = []; document.getElementById("lista-documentos").replaceChildren();
        document.getElementById("total-documentos").textContent = "—";
        document.getElementById("alcance-documentos").textContent = "Inventario no disponible";
        document.getElementById("estado-base").textContent = "Sin verificar";
        document.getElementById("detalle-base").textContent = "No se pudo consultar el inventario";
    } finally { boton.disabled = false; document.getElementById("lista-documentos").setAttribute("aria-busy", "false"); }
}
function renderizarDocumentos() {
    const contenedor = document.getElementById("lista-documentos"); contenedor.replaceChildren();
    const consulta = document.getElementById("buscar-documentos").value.trim().toLocaleLowerCase("es");
    const grupos = new Map(); let visibles = 0;
    for (const doc of documentosDisponibles) {
        const meta = doc.metadatos || {};
        if (consulta && ![doc.clave, doc.categoria, ...Object.values(meta)].join(" ").toLocaleLowerCase("es").includes(consulta)) continue;
        visibles++;
        const categoria = meta.codigo_documental ? "Documentación PIMS" : /normativa|iso|ley/i.test(doc.categoria) ? "Normativa" : /institucional/i.test(doc.categoria) ? "Documentación institucional" : "Otras fuentes";
        if (!grupos.has(categoria)) grupos.set(categoria, []);
        grupos.get(categoria).push(doc);
    }
    for (const [nombre, documentos] of grupos) {
        const grupo = document.createElement("section"); grupo.className = "grupo-documentos";
        const h = document.createElement("h3"); h.textContent = `${nombre} · ${documentos.length}`; grupo.appendChild(h);
        for (const doc of documentos) {
            const meta = doc.metadatos || {}; const tarjeta = document.createElement("article"); tarjeta.className = "documento";
            const info = document.createElement("div"); const codigo = document.createElement("span"); codigo.className = "codigo";
            codigo.textContent = meta.codigo_documental || doc.clave; info.appendChild(codigo);
            const titulo = document.createElement("h4"); titulo.textContent = meta.titulo || String(doc.clave).split("/").pop(); info.appendChild(titulo);
            parrafo(info, `Versión: ${meta.version || "No declarada"} · Tipo: ${doc.categoria || "No informado"}`);
            tarjeta.appendChild(info);
            const estado = document.createElement("p"); estado.textContent = meta.aprobacion || meta.estado || meta.verificacion || "Estado no declarado"; tarjeta.appendChild(estado);
            const detalle = document.createElement("details"); const sum = document.createElement("summary"); sum.textContent = "Procedencia y metadatos disponibles"; detalle.appendChild(sum);
            for (const [clave, valor] of Object.entries(meta)) {
                if (valor !== null && typeof valor !== "object") parrafo(detalle, `${clave.replaceAll("_", " ")}: ${valor}`);
            }
            parrafo(detalle, `Fragmentos: ${doc.fragmentos ?? "No informado"} · Indexados: ${doc.indexados ?? "No informado"}`);
            parrafo(detalle, `SHA256: ${doc.sha256 || "No informado"}`);
            tarjeta.appendChild(detalle); grupo.appendChild(tarjeta);
        }
        contenedor.appendChild(grupo);
    }
    document.getElementById("estado-documentos").textContent = documentosDisponibles.length ? `Mostrando ${visibles} de ${documentosDisponibles.length} fuentes documentales.` : "No hay documentos disponibles en el inventario.";
}
document.getElementById("buscar-documentos").addEventListener("input", renderizarDocumentos);
document.getElementById("recargar-documentos").addEventListener("click", cargarDocumentos);
cargarDocumentos();

const navegacionMovil = window.matchMedia("(max-width: 600px)");
function asegurarNavegacionVisible() {
    if (!window.matchMedia("(max-width: 600px)").matches) return;
    const lista = document.querySelector('[role="tablist"]');
    const activo = lista.querySelector('[aria-selected="true"]');
    const rect = activo.getBoundingClientRect();
    const borde = lista.getBoundingClientRect();
    lista.scrollLeft += rect.left - borde.left - (lista.clientWidth - rect.width) / 2;
}
function orientarNavegacion() {
    document.querySelector('[role="tablist"]').setAttribute("aria-orientation", navegacionMovil.matches ? "horizontal" : "vertical");
    asegurarNavegacionVisible();
}
navegacionMovil.addEventListener("change", orientarNavegacion);
orientarNavegacion();


// Evidence is scoped to the selected response, never to a fictitious agent stage.
let evidenciaOculta = false;
function actualizarVisibilidadEvidencia() {
    const vista = document.getElementById("contenido-principal").dataset.vista;
    const agente = ["evaluacion", "resultados"].includes(vista);
    document.getElementById("alcance-evidencia").textContent = ultimoResultado
        ? (vista === "evaluacion" ? "Fuentes de la respuesta seleccionada. El nuevo escenario todavía no ha sido analizado." : "Referencias devueltas por el servidor para esta evaluación.")
        : "Se mostrarán solo las fuentes asociadas a la respuesta.";
    document.getElementById("contexto-evidencia").hidden = !agente || evidenciaOculta;
    document.querySelector(".workspace-layout").classList.toggle("sin-evidencia", !agente || evidenciaOculta);
    const boton = document.getElementById("alternar-evidencia");
    boton.hidden = !agente;
    boton.setAttribute("aria-expanded", String(agente && !evidenciaOculta));
    boton.textContent = evidenciaOculta ? "Mostrar evidencia" : "Ocultar evidencia";
    document.getElementById("tab-resultados").hidden = !agente || vista === "resultados";
}
document.getElementById("alternar-evidencia").addEventListener("click", () => {
    evidenciaOculta = !evidenciaOculta;
    actualizarVisibilidadEvidencia();
    if (!evidenciaOculta) {
        const panel = document.getElementById("contexto-evidencia");
        if (window.matchMedia("(max-width: 1199px)").matches) panel.scrollIntoView({block: "start", behavior: "instant"});
        panel.focus({preventScroll: true});
    }
});
document.getElementById("tab-resultados").addEventListener("click", () => cambiarPestana("resultados", true));
for (const nombre of ["medidas", "reportes"]) {
    document.querySelectorAll(`[data-ir-${nombre}]`).forEach(b => b.addEventListener("click", () => cambiarPestana(nombre, true)));
}
function actualizarEvidencia(contenido, procesando = false) {
    const cuerpo = document.getElementById("contenido-evidencia");
    const estado = document.getElementById("estado-evidencia");
    cuerpo.replaceChildren();
    if (!contenido) {
        estado.textContent = procesando ? "Solicitud en proceso · esperando respuesta." : "Sin evaluación seleccionada.";
        const vacio = document.createElement("div"); vacio.className = "evidencia-vacia";
        const titulo = document.createElement("h3"); titulo.textContent = procesando ? "Esperando el sustento del análisis" : "El sustento aparece con la respuesta";
        vacio.appendChild(titulo);
        parrafo(vacio, procesando ? "Las referencias se mostrarán cuando el servidor entregue el análisis. No hay información sobre etapas intermedias." : "Después del análisis podrás explorar las fuentes recuperadas, los controles relacionados y su trazabilidad.");
        cuerpo.appendChild(vacio); return;
    }
    const id = contenido.experimento_id || contenido.evaluacion_id;
    estado.textContent = id ? `Evaluación: ${id}` : "Evidencia de la evaluación actual";
    const grupos = [
        ["Controles ISO relacionados", contenido.referencias_iso || []],
        ["Referencias legales relacionadas", contenido.referencias_ley || []],
        ["Aplicaciones RAG declaradas", contenido.referencias_rag || []],
        ["Fragmentos y fuentes recuperados", contenido.fuentes_rag || []]
    ];
    let total = 0;
    for (const [nombre, fuentes] of grupos) {
        if (!fuentes.length) continue;
        total += fuentes.length;
        const seccion = document.createElement("section"); seccion.className = "evidencia-grupo";
        const titulo = document.createElement("h3"); titulo.textContent = `${nombre} · ${fuentes.length}`; seccion.appendChild(titulo);
        for (const fuente of fuentes) {
            const tarjeta = document.createElement("details"); tarjeta.className = "evidencia-item";
            const sum = document.createElement("summary");
            sum.textContent = [fuente.codigo_documental || fuente.codigo || (fuente.articulo ? `Artículo ${fuente.articulo}` : fuente.fuente_id || fuente.id), fuente.nombre || fuente.titulo || (fuente.archivo ? fuente.archivo.split("/").pop() : "Referencia sin nombre")].filter(Boolean).join(" · ");
            tarjeta.appendChild(sum);
            for (const [campo, etiqueta] of [["estado", "Estado informado"], ["riesgo", "Riesgo relacionado"], ["version", "Versión"], ["archivo", "Origen"], ["localizador", "Localizador"], ["pagina", "Página"], ["fragmento", "Fragmento"], ["linea", "Línea"], ["evidencia", "Evidencia citada"], ["cita_normativa", "Cita normativa"], ["cita", "Cita"], ["texto", "Fragmento recuperado"], ["aplicacion", "Aplicación propuesta"], ["sha256", "SHA256"]]) {
                if (fuente[campo] !== null && fuente[campo] !== undefined && fuente[campo] !== "") parrafo(tarjeta, `${etiqueta}: ${fuente[campo]}`);
            }
            if (!fuente.estado) parrafo(tarjeta, "No se informa un estado de validación en esta referencia.");
            let url = fuente.fuente;
            if (fuente.codigo_documental && /^[a-f0-9]{64}$/.test(fuente.sha256) && Number.isInteger(fuente.fragmento)) url = `/api/fuente-rag/${fuente.sha256}/${fuente.fragmento}`;
            if (typeof url === "string" && /^\/api\/fuente-(?:iso|ley|rag)\//.test(url)) {
                const enlace = document.createElement("a"); enlace.href = url; enlace.target = "_blank"; enlace.rel = "noopener noreferrer"; enlace.textContent = "Cotejar fuente documental"; tarjeta.appendChild(enlace);
            }
            seccion.appendChild(tarjeta);
        }
        cuerpo.appendChild(seccion);
    }
    if (!total) parrafo(cuerpo, "Esta evaluación no incluye referencias documentales. No se presume sustento ni cumplimiento.");
    if (contenido.estado_rag) parrafo(cuerpo, contenido.estado_rag);
}
actualizarVisibilidadEvidencia();
