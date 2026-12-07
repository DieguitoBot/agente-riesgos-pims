const form = document.getElementById("formRiesgo");
const resultado = document.getElementById("resultado");
let ultimoResultado = null;
let controladorEvaluacion = null;
let evaluacionEnCurso = false;
let trabajoActivoId = null;
let temporizadorEspera = null;
let temporizadorSondeo = null;
let asincronoDisponible = document.body.dataset.entorno === "vps";
const CLAVE_TRABAJO_ACTIVO = "pims_v3_trabajo_activo";
const errorBox = document.getElementById("error");

async function leerJsonSeguro(respuesta) {
    const texto = await respuesta.text();
    if (!texto) return {};
    try {
        return JSON.parse(texto);
    } catch {
        return {};
    }
}

function formatearDuracion(segundosTotales) {
    const seg = Math.max(0, Math.floor(segundosTotales));
    if (seg < 60) return `${seg} s`;
    const min = Math.floor(seg / 60);
    const resto = seg % 60;
    return `${min} min ${String(resto).padStart(2, "0")} s`;
}

function generarClaveIdempotencia() {
    const aleatorio = (window.crypto && typeof window.crypto.randomUUID === "function")
        ? window.crypto.randomUUID().replaceAll("-", "").slice(0, 16)
        : Math.random().toString(36).slice(2, 14);
    return `ui-${Date.now().toString(36)}-${aleatorio}`;
}

function usarFlujoAsincrono() {
    return asincronoDisponible || document.body.dataset.entorno === "vps";
}

function guardarTrabajoLocal(trabajo) {
    try {
        localStorage.setItem(CLAVE_TRABAJO_ACTIVO, JSON.stringify({
            trabajo_id: trabajo.trabajo_id,
            iniciado_en: trabajo.iniciado_en || trabajo.creado_en || new Date().toISOString(),
        }));
    } catch {
        // Ignorar si almacenamiento local está restringido.
    }
}

function leerTrabajoLocal() {
    try {
        const crudo = localStorage.getItem(CLAVE_TRABAJO_ACTIVO);
        return crudo ? JSON.parse(crudo) : null;
    } catch {
        return null;
    }
}

function limpiarTrabajoLocal() {
    try {
        localStorage.removeItem(CLAVE_TRABAJO_ACTIVO);
    } catch {
        // Ignorar si almacenamiento local está restringido.
    }
}

function extraerNombreArchivo(cabecera, respaldo) {
    const match = /filename\*?=(?:UTF-8''|")?([^";\r\n"]+)/i.exec(cabecera || "");
    if (!match) return respaldo;
    try {
        return decodeURIComponent(match[1].replace(/^"+|"+$/g, ""));
    } catch {
        return match[1].replace(/^"+|"+$/g, "") || respaldo;
    }
}

async function descargarReporteSeguro(url, nombreRespaldo, elementoError) {
    if (elementoError) {
        elementoError.textContent = "";
        elementoError.classList.add("oculto");
    }
    try {
        const respuesta = await fetch(url, { credentials: "same-origin", cache: "no-store" });
        if (!respuesta.ok) {
            const datos = await leerJsonSeguro(respuesta);
            throw new Error(datos.error || `No se pudo descargar el reporte (HTTP ${respuesta.status}).`);
        }
        const blob = await respuesta.blob();
        const nombre = extraerNombreArchivo(respuesta.headers.get("Content-Disposition"), nombreRespaldo);
        const enlaceUrl = URL.createObjectURL(blob);
        const enlace = document.createElement("a");
        enlace.href = enlaceUrl;
        enlace.download = nombre;
        document.body.appendChild(enlace);
        enlace.click();
        enlace.remove();
        setTimeout(() => URL.revokeObjectURL(enlaceUrl), 1000);
    } catch (error) {
        const destino = elementoError || errorBox;
        destino.textContent = `Error al descargar el reporte: ${error.message}`;
        destino.classList.remove("oculto");
    }
}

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

function actualizarCronometroEspera(inicioMs) {
    const tiempo = document.getElementById("tiempo-espera");
    if (temporizadorEspera) clearInterval(temporizadorEspera);
    const pintar = () => {
        const segundos = Math.max(0, (Date.now() - inicioMs) / 1000);
        tiempo.textContent = `Tiempo transcurrido: ${formatearDuracion(segundos)} · Puedes consultar las otras secciones o recargar sin perder el seguimiento.`;
    };
    tiempo.hidden = false;
    pintar();
    temporizadorEspera = setInterval(pintar, 1000);
}

function bloquearFormularioEvaluacion(mensajeProgreso, inicioMs, { cancelacionSolicitada = false } = {}) {
    const boton = form.querySelector('button[type="submit"]');
    const cancelar = document.getElementById("cancelar-analisis");
    evaluacionEnCurso = true;
    boton.disabled = true;
    boton.textContent = "Procesando…";
    document.getElementById("modelo").disabled = true;
    form.setAttribute("aria-busy", "true");
    cancelar.hidden = false;
    cancelar.disabled = cancelacionSolicitada;
    cancelar.textContent = cancelacionSolicitada ? "Cancelación solicitada" : "Cancelar análisis";
    document.getElementById("progreso-analisis").textContent = mensajeProgreso;
    actualizarCronometroEspera(inicioMs);
}

function liberarFormularioEvaluacion() {
    if (temporizadorEspera) { clearInterval(temporizadorEspera); temporizadorEspera = null; }
    if (temporizadorSondeo) { clearTimeout(temporizadorSondeo); temporizadorSondeo = null; }
    controladorEvaluacion = null;
    evaluacionEnCurso = false;
    trabajoActivoId = null;
    form.setAttribute("aria-busy", "false");
    const cancelar = document.getElementById("cancelar-analisis");
    cancelar.hidden = true;
    cancelar.disabled = false;
    cancelar.textContent = "Cancelar análisis";
    document.getElementById("progreso-analisis").textContent = "";
    const tiempo = document.getElementById("tiempo-espera");
    tiempo.hidden = true;
    tiempo.textContent = "";
    const boton = form.querySelector('button[type="submit"]');
    boton.disabled = false;
    boton.textContent = "Iniciar análisis de riesgos";
    document.getElementById("modelo").disabled = false;
}

function actualizarEstadoTrabajoUI(trabajo) {
    const marcaTiempo = Date.parse(trabajo.iniciado_en || trabajo.creado_en || "");
    const inicioMs = Number.isFinite(marcaTiempo) ? marcaTiempo : Date.now();
    const idCorto = String(trabajo.trabajo_id || "").slice(0, 8);
    let textoEstado = "";
    if (trabajo.estado === "pendiente") {
        document.getElementById("resumen-estado").textContent = "Pendiente en cola";
        textoEstado = `Estado: pendiente en cola (trabajo ${idCorto}). Esperando turno en el worker independiente.`;
    } else if (trabajo.cancelacion_solicitada) {
        document.getElementById("resumen-estado").textContent = "Cancelación solicitada";
        textoEstado = `Estado: cancelación solicitada con inferencia en curso (trabajo ${idCorto}). No se garantiza detención remota en Ollama; esperando conciliación del estado final.`;
    } else {
        document.getElementById("resumen-estado").textContent = "En ejecución";
        textoEstado = `Estado: en ejecución con IA local (trabajo ${idCorto}). En CPU puede tardar entre 9 y 11 minutos; puedes navegar por las demás secciones o recargar sin perder el seguimiento.`;
    }
    trabajoActivoId = trabajo.trabajo_id;
    guardarTrabajoLocal(trabajo);
    bloquearFormularioEvaluacion(textoEstado, inicioMs, {
        cancelacionSolicitada: Boolean(trabajo.cancelacion_solicitada),
    });
}

async function finalizarTrabajoTerminal(trabajo) {
    limpiarTrabajoLocal();
    liberarFormularioEvaluacion();
    if (trabajo.estado === "completado") {
        let datosResultado = trabajo.resultado;
        if (!datosResultado && trabajo.evaluacion_id) {
            const resp = await fetch(`/api/experimento/evaluaciones/${encodeURIComponent(trabajo.evaluacion_id)}`, {
                credentials: "same-origin", cache: "no-store",
            });
            if (resp.ok) {
                const detalle = await leerJsonSeguro(resp);
                if (detalle.resultado) {
                    datosResultado = { ...detalle.resultado, experimento_id: detalle.id };
                }
            }
        }
        if (datosResultado) {
            presentarResultado({
                ...datosResultado,
                experimento_id: trabajo.evaluacion_id || datosResultado.experimento_id || datosResultado.evaluacion_id,
            });
        } else {
            document.getElementById("resumen-estado").textContent = "Completado";
            errorBox.textContent = "La evaluación finalizó; recarga el historial para abrir su detalle.";
            errorBox.classList.remove("oculto");
        }
        await cargarHistorial();
        void comprobarOllama();
        return;
    }
    if (trabajo.estado === "cancelado") {
        document.getElementById("resumen-estado").textContent = "Cancelado";
        errorBox.textContent = trabajo.detalle_estado || "La evaluación pendiente fue cancelada antes de iniciar la inferencia.";
        errorBox.classList.remove("oculto");
        actualizarEvidencia(ultimoResultado);
        void comprobarOllama();
        return;
    }
    document.getElementById("resumen-estado").textContent = trabajo.estado === "interrumpido" ? "Interrumpido" : "Fallido";
    const avisoIncierto = trabajo.codigo_error === "timeout_ollama_incierto"
        ? " Revisa el historial y el estado de Ollama antes de reintentar para evitar ejecuciones duplicadas."
        : "";
    errorBox.textContent = (trabajo.error || trabajo.detalle_estado || "La evaluación no pudo completarse.") + avisoIncierto;
    errorBox.classList.remove("oculto");
    actualizarEvidencia(ultimoResultado);
    await cargarHistorial();
    void comprobarOllama();
}

function programarSondeoTrabajo(trabajoId, esperaMs = 5000, fallosSeguidos = 0) {
    if (temporizadorSondeo) clearTimeout(temporizadorSondeo);
    temporizadorSondeo = setTimeout(async () => {
        if (trabajoActivoId !== trabajoId) return;
        try {
            const respuesta = await fetch(`/api/evaluaciones/asincronas/${encodeURIComponent(trabajoId)}`, {
                credentials: "same-origin",
                cache: "no-store",
            });
            const retryAfter = Number.parseInt(respuesta.headers.get("Retry-After") || "", 10);
            const siguienteMs = Number.isFinite(retryAfter) && retryAfter > 0
                ? Math.min(30000, Math.max(2000, retryAfter * 1000))
                : 5000;
            if (respuesta.status === 429 || respuesta.status === 503) {
                const nuevosFallos = fallosSeguidos + 1;
                document.getElementById("progreso-analisis").textContent =
                    `Seguimiento temporalmente ocupado (HTTP ${respuesta.status}). Reintentando automáticamente sin perder el trabajo…`;
                programarSondeoTrabajo(trabajoId, Math.max(siguienteMs, 6000), nuevosFallos);
                return;
            }
            const trabajo = await leerJsonSeguro(respuesta);
            if (respuesta.status === 404) {
                limpiarTrabajoLocal();
                liberarFormularioEvaluacion();
                document.getElementById("resumen-estado").textContent = "Sin resultado";
                errorBox.textContent = trabajo.error || "El trabajo no figura en la cola activa. Revisa el historial antes de reenviar.";
                errorBox.classList.remove("oculto");
                return;
            }
            if (!respuesta.ok) {
                throw new Error(trabajo.error || `Error HTTP ${respuesta.status} al consultar el estado del trabajo.`);
            }
            if (trabajo.estado === "pendiente" || trabajo.estado === "en_curso") {
                actualizarEstadoTrabajoUI(trabajo);
                programarSondeoTrabajo(trabajoId, siguienteMs, 0);
                return;
            }
            await finalizarTrabajoTerminal(trabajo);
        } catch (error) {
            const nuevosFallos = fallosSeguidos + 1;
            if (nuevosFallos >= 40) {
                liberarFormularioEvaluacion();
                document.getElementById("resumen-estado").textContent = "Sin conexión";
                errorBox.textContent = `Se perdió la comunicación durante el seguimiento (${error.message}). Recarga la página o revisa el historial para recuperar el estado real del trabajo.`;
                errorBox.classList.remove("oculto");
                return;
            }
            const esperaReintento = Math.min(15000, 3000 + nuevosFallos * 1500);
            document.getElementById("progreso-analisis").textContent =
                `Conexión intermitente al consultar el trabajo (${error.message}). Reintentando automáticamente…`;
            programarSondeoTrabajo(trabajoId, esperaReintento, nuevosFallos);
        }
    }, esperaMs);
}

async function recuperarTrabajoActivo() {
    if (!usarFlujoAsincrono()) return;
    const guardado = leerTrabajoLocal();
    try {
        const respuesta = await fetch("/api/evaluaciones/asincronas?limite=5", {
            credentials: "same-origin",
            cache: "no-store",
        });
        if (respuesta.ok) {
            const datos = await leerJsonSeguro(respuesta);
            const lista = datos.trabajos || [];
            const activo = lista.find(t => t.estado === "en_curso" || t.estado === "pendiente");
            if (activo) {
                errorBox.classList.add("oculto");
                actualizarEvidencia(null, true);
                actualizarEstadoTrabajoUI(activo);
                programarSondeoTrabajo(activo.trabajo_id, 2500, 0);
                return;
            }
        }
    } catch {
        // Si falla el listado, intentar con el trabajo recordado en localStorage.
    }
    if (!guardado?.trabajo_id) return;
    try {
        const resp = await fetch(`/api/evaluaciones/asincronas/${encodeURIComponent(guardado.trabajo_id)}`, {
            credentials: "same-origin",
            cache: "no-store",
        });
        if (!resp.ok) {
            if (resp.status === 404 || resp.status === 403) limpiarTrabajoLocal();
            return;
        }
        const trabajo = await leerJsonSeguro(resp);
        if (trabajo.estado === "pendiente" || trabajo.estado === "en_curso") {
            actualizarEvidencia(null, true);
            actualizarEstadoTrabajoUI(trabajo);
            programarSondeoTrabajo(trabajo.trabajo_id, 2500, 0);
        } else {
            await finalizarTrabajoTerminal(trabajo);
        }
    } catch {
        // Mantener referencia local hasta que regrese la conexión.
    }
}

form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (evaluacionEnCurso || controladorEvaluacion) return;

    const descripcionCampo = document.getElementById("descripcion");
    const descripcion = descripcionCampo.value.trim();
    const probabilidad = Number(document.getElementById("probabilidad").value);
    const impacto = Number(document.getElementById("impacto").value);
    if (!descripcion) {
        errorBox.textContent = "Describe el escenario de tratamiento antes de iniciar el análisis.";
        errorBox.classList.remove("oculto");
        descripcionCampo.focus();
        return;
    }
    if (descripcion.length > 20000) {
        errorBox.textContent = "La descripción no puede superar 20 000 caracteres.";
        errorBox.classList.remove("oculto");
        descripcionCampo.focus();
        return;
    }
    if (!Number.isInteger(probabilidad) || probabilidad < 1 || probabilidad > 5
        || !Number.isInteger(impacto) || impacto < 1 || impacto > 5) {
        errorBox.textContent = "Probabilidad e impacto deben ser valores enteros entre 1 y 5.";
        errorBox.classList.remove("oculto");
        return;
    }

    ultimoResultado = null;
    reiniciarResumen();
    cambiarPestana("evaluacion");
    document.getElementById("exportar-reporte").disabled = true;
    document.getElementById("imprimir-reporte").hidden = true;
    resultado.classList.add("oculto");
    errorBox.classList.add("oculto");

    const datos = {
        descripcion,
        probabilidad,
        impacto,
        categorias: listaSeleccionada(),
        rol_privacidad: document.getElementById("rol_privacidad").value,
        modelo: document.getElementById("modelo").value || null,
        exigir_ia: true
    };

    if (usarFlujoAsincrono()) {
        const inicioMs = Date.now();
        document.getElementById("resumen-estado").textContent = "Registrando solicitud";
        bloquearFormularioEvaluacion("Registrando evaluación en la cola asíncrona…", inicioMs);
        try {
            const claveIdem = generarClaveIdempotencia();
            const respuesta = await fetch("/api/evaluaciones/asincronas", {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "Idempotency-Key": claveIdem,
                },
                body: JSON.stringify(datos),
            });
            const contenido = await leerJsonSeguro(respuesta);
            if (!respuesta.ok) {
                const reintento = respuesta.headers.get("Retry-After");
                const extra = respuesta.status === 429 && reintento
                    ? ` Intenta nuevamente después de ${reintento} segundos.`
                    : "";
                throw new Error((contenido.error || `No se pudo registrar la evaluación (HTTP ${respuesta.status}).`) + extra);
            }
            if (contenido.estado === "pendiente" || contenido.estado === "en_curso") {
                actualizarEstadoTrabajoUI(contenido);
                void comprobarOllama();
                const retryAfter = Number.parseInt(respuesta.headers.get("Retry-After") || "5", 10);
                const esperaMs = Number.isFinite(retryAfter) && retryAfter > 0 ? Math.min(30000, Math.max(2000, retryAfter * 1000)) : 5000;
                programarSondeoTrabajo(contenido.trabajo_id, esperaMs, 0);
            } else {
                await finalizarTrabajoTerminal(contenido);
            }
        } catch (error) {
            liberarFormularioEvaluacion();
            document.getElementById("resumen-estado").textContent = "Sin resultado";
            cambiarPestana("evaluacion", true);
            errorBox.textContent = error.message;
            errorBox.classList.remove("oculto");
            actualizarEvidencia(null);
        }
        return;
    }

    // Respaldo síncrono únicamente en modo local sin tabla de cola asíncrona.
    const inicio = Date.now();
    document.getElementById("resumen-estado").textContent = "Procesando";
    controladorEvaluacion = new AbortController();
    bloquearFormularioEvaluacion(
        "Procesando con IA local y recuperación documental. La solicitud puede tardar varios minutos; las fuentes disponibles se mostrarán al recibir la respuesta.",
        inicio,
    );
    try {
        const respuesta = await fetch("/api/evaluar", {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(datos),
            signal: controladorEvaluacion.signal
        });
        const contenido = await leerJsonSeguro(respuesta);
        if (!respuesta.ok) {
            throw new Error((contenido.error || `No se pudo realizar la evaluación (HTTP ${respuesta.status}).`) +
                (contenido.codigo === "ia_no_disponible" ? " No se generó un reporte de IA. Comprueba Ollama, selecciona otro modelo instalado o vuelve a evaluar." : ""));
        }
        presentarResultado(contenido);
        await cargarHistorial();
    } catch (error) {
        const cancelado = error.name === "AbortError";
        document.getElementById("resumen-estado").textContent = cancelado ? "Cancelado" : "Sin resultado";
        cambiarPestana("evaluacion", true);
        errorBox.textContent = cancelado
            ? "Se canceló la espera en este navegador. El servidor puede seguir procesando y guardar la evaluación; revisa el historial antes de reintentar."
            : error.message;
        errorBox.classList.remove("oculto");
        actualizarEvidencia(null);
    } finally {
        liberarFormularioEvaluacion();
    }
});

document.getElementById("cancelar-analisis").addEventListener("click", async () => {
    if (trabajoActivoId) {
        const botonCancelar = document.getElementById("cancelar-analisis");
        botonCancelar.disabled = true;
        botonCancelar.textContent = "Solicitando cancelación…";
        try {
            const respuesta = await fetch(`/api/evaluaciones/asincronas/${encodeURIComponent(trabajoActivoId)}/cancelar`, {
                method: "POST",
                credentials: "same-origin",
            });
            const datos = await leerJsonSeguro(respuesta);
            if (!respuesta.ok && respuesta.status !== 202) {
                throw new Error(datos.error || `No se pudo cancelar el trabajo (HTTP ${respuesta.status}).`);
            }
            if (respuesta.status === 200 && (datos.estado === "cancelado" || datos.cancelacion_remota_confirmada)) {
                limpiarTrabajoLocal();
                liberarFormularioEvaluacion();
                document.getElementById("resumen-estado").textContent = "Cancelado";
                errorBox.textContent = datos.mensaje || "Trabajo pendiente cancelado antes de iniciar la inferencia.";
                errorBox.classList.remove("oculto");
                actualizarEvidencia(ultimoResultado);
                void comprobarOllama();
                return;
            }
            if (respuesta.status === 202) {
                document.getElementById("resumen-estado").textContent = "Cancelación solicitada";
                document.getElementById("progreso-analisis").textContent =
                    datos.mensaje || "Cancelación solicitada; la inferencia ya está en curso en Ollama. Esperando conciliación del estado final.";
                botonCancelar.textContent = "Cancelación solicitada";
                botonCancelar.disabled = true;
                return;
            }
            await finalizarTrabajoTerminal(datos);
        } catch (error) {
            botonCancelar.disabled = false;
            botonCancelar.textContent = "Cancelar análisis";
            errorBox.textContent = error.message;
            errorBox.classList.remove("oculto");
        }
        return;
    }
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
    const errorReportes = document.getElementById("error-reportes");
    if (errorReportes) { errorReportes.textContent = ""; errorReportes.classList.add("oculto"); }
    if (!ultimoResultado || !ultimoResultado.reporte_texto) {
        if (errorReportes) {
            errorReportes.textContent = "No hay contenido de reporte disponible para exportar.";
            errorReportes.classList.remove("oculto");
        }
        return;
    }
    const r = ultimoResultado;
    const texto = r.reporte_texto;
    const url = URL.createObjectURL(new Blob([texto], {type: "text/plain;charset=utf-8"}));
    const enlace = document.createElement("a");
    enlace.href = url;
    enlace.download = `reporte-riesgos-${r.experimento_id || r.evaluacion_id || "privacidad"}.txt`;
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
});


async function comprobarOllama() {
    const estado = document.getElementById("estado-ollama");
    const estadoMemoria = document.getElementById("estado-modelo-memoria");
    const boton = document.getElementById("comprobar-ollama");
    const resumenServicio = document.getElementById("servicio-resumen");
    boton.disabled = true;
    estado.textContent = "Comprobando conexión del servicio y Ollama…";
    if (estadoMemoria) estadoMemoria.textContent = "";
    resumenServicio.textContent = "Comprobando servicio…";
    resumenServicio.dataset.estado = "pendiente";
    try {
        const respuesta = await fetch("/api/estado", {
            credentials: "same-origin",
            cache: "no-store",
        });
        const datos = await leerJsonSeguro(respuesta);
        if (respuesta.status === 503) {
            estado.textContent = datos.error || "Servicio temporalmente no disponible (HTTP 503).";
            resumenServicio.textContent = "● Servicio temporalmente no disponible";
            resumenServicio.dataset.estado = "error";
            return;
        }
        if (!respuesta.ok) {
            throw new Error(datos.error || `El servidor respondió HTTP ${respuesta.status}.`);
        }

        asincronoDisponible = Boolean(datos.asincrono_disponible) || document.body.dataset.entorno === "vps";

        const selector = document.getElementById("modelo");
        const seleccionado = selector.value;
        selector.replaceChildren();
        const listaModelos = (datos.modelos_generacion && datos.modelos_generacion.length)
            ? datos.modelos_generacion
            : (datos.modelos_instalados || []);
        const modelos = [...new Set([datos.modelo, ...listaModelos])].filter(Boolean);
        modelos.forEach(modelo => {
            const opcion = document.createElement("option");
            opcion.value = modelo;
            opcion.textContent = modelo;
            selector.appendChild(opcion);
        });
        if (modelos.length) {
            selector.value = modelos.includes(seleccionado) ? seleccionado : datos.modelo;
        }

        if (datos.base_documental_disponible) {
            document.getElementById("estado-base").textContent = "Disponible";
            const extraEmbed = datos.embeddings_disponible ? " · Embeddings disponibles" : "";
            document.getElementById("detalle-base").textContent =
                `PostgreSQL (${datos.documentos_count ?? 0} documentos)${extraEmbed}`;
        } else {
            document.getElementById("estado-base").textContent = "No disponible";
            document.getElementById("detalle-base").textContent = "PostgreSQL temporalmente no disponible";
        }

        if (datos.estado_general === "generando") {
            resumenServicio.textContent = "● Generando respuesta";
            resumenServicio.dataset.estado = "procesando";
            estado.textContent = `Servicio disponible · Ollama conectado · Modelo ${datos.modelo} generando una respuesta.`;
            if (estadoMemoria) {
                estadoMemoria.textContent = datos.trabajos_pendientes > 0
                    ? `En ejecución activa · Pendientes en cola: ${datos.trabajos_pendientes}.`
                    : "El modelo está generando una respuesta actualmente.";
            }
        } else if (datos.estado_general === "disponible") {
            resumenServicio.textContent = "● Servicio disponible";
            resumenServicio.dataset.estado = "activo";
            estado.textContent = `Ollama conectado · Modelo ${datos.modelo} disponible para inferencia.`;
            if (estadoMemoria) {
                estadoMemoria.textContent = datos.modelo_cargado
                    ? "Estado en memoria: cargado actualmente en RAM."
                    : "Estado en memoria: en reposo fuera de RAM (se cargará automáticamente al evaluar).";
            }
        } else if (datos.estado_general === "degradado") {
            resumenServicio.textContent = "● Modelo no disponible";
            resumenServicio.dataset.estado = "aviso";
            estado.textContent = `Ollama conectado, pero el modelo ${datos.modelo} no está instalado.`;
            if (estadoMemoria) {
                estadoMemoria.textContent = `Modelos instalados: ${(datos.modelos_instalados || []).join(", ") || "ninguno"}.`;
            }
        } else {
            resumenServicio.textContent = "● Servicio temporalmente no disponible";
            resumenServicio.dataset.estado = "error";
            estado.textContent = datos.resumen || datos.mensaje || "Servicio temporalmente no disponible.";
            if (estadoMemoria) {
                estadoMemoria.textContent = datos.ollama_conectado
                    ? "Ollama conectado; verifica la disponibilidad de PostgreSQL."
                    : "Ollama no responde temporalmente.";
            }
        }
    } catch (error) {
        estado.textContent = `Error de comunicación al comprobar el estado: ${error.message}`;
        if (estadoMemoria) estadoMemoria.textContent = "";
        resumenServicio.textContent = "● Error de comunicación";
        resumenServicio.dataset.estado = "error";
    } finally {
        boton.disabled = false;
    }
}
document.getElementById("comprobar-ollama").addEventListener("click", comprobarOllama);
comprobarOllama().then(() => recuperarTrabajoActivo());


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
    const riesgos = contenido.analisis_ia?.riesgos_identificados || [];
    const recs = contenido.recomendaciones || [];
    document.getElementById("resumen-estado").textContent = "Completado";
    document.getElementById("tab-resultados").disabled = false;
    document.getElementById("resumen-nivel").textContent = contenido.nivel;
    document.getElementById("resumen-nivel").closest(".indicador").dataset.riesgo = contenido.nivel;
    document.getElementById("resumen-puntaje").textContent = `${contenido.puntaje} de 25 · Tu valoración`;
    document.getElementById("resumen-riesgos").textContent = riesgos.length;
    document.getElementById("resumen-medidas").textContent = recs.length;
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

    mostrarTarjetas("riesgos", contenido.analisis_ia?.riesgos_identificados || [],
        "No se identificaron riesgos con la información disponible.", (tarjeta, item) => {
            parrafo(tarjeta, item.riesgo);
            parrafo(tarjeta, item.explicacion);
            for (const [campo, titulo] of Object.entries({evidencia: "Hecho del escenario",
                amenaza: "Amenaza", vulnerabilidad: "Vulnerabilidad", dano_personas: "Daño posible a las personas",
                medida_concreta: "Medida propuesta", verificacion: "Cómo verificar la medida", prioridad: "Prioridad propuesta"})) {
                if (item[campo]) parrafo(tarjeta, `${titulo}: ${item[campo]}`);
            }
        });
    const consecuencias = contenido.analisis_ia?.consecuencias || [];
    llenarLista("consecuencias", consecuencias.length
        ? consecuencias : ["Consulta las consecuencias descritas en la justificación del informe breve."]);
    const recomendaciones = contenido.recomendaciones || [];
    llenarLista("recomendaciones", recomendaciones);
    llenarLista("recomendaciones-respuesta", recomendaciones);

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
    const errorReportes = document.getElementById("error-reportes");
    if (errorReportes) { errorReportes.textContent = ""; errorReportes.classList.add("oculto"); }
    const id = ultimoResultado?.experimento_id;
    document.getElementById("estado-reportes").textContent = ultimoResultado
        ? `Evaluación seleccionada: ${id || ultimoResultado.evaluacion_id || "sin identificador persistido"}. ${ultimoResultado.nivel} · ${ultimoResultado.puntaje}/25.`
        : "Todavía no hay una evaluación seleccionada.";
    if (!id) return;
    for (const [formato, titulo, ext] of [
        ["csv", "Tabla de tratamiento · CSV", "csv"],
        ["txt", "Análisis con plan · TXT", "txt"],
        ["base", "Reporte original · TXT", "txt"],
    ]) {
        const a = document.createElement("a"); a.className = "enlace-boton secundario";
        const url = `/api/experimento/evaluaciones/${encodeURIComponent(id)}/reporte?formato=${formato}`;
        a.href = url;
        a.textContent = titulo;
        a.addEventListener("click", evento => {
            evento.preventDefault();
            void descargarReporteSeguro(url, `pims-v3-${id}-${formato}.${ext}`, errorReportes);
        });
        contenedor.appendChild(a);
    }
}
function estadoDocumental(meta) {
    if (meta.aprobacion) {
        const texto = String(meta.aprobacion).trim();
        if (meta.simulado && !/simul/i.test(texto)) return `Simulación académica · ${texto}`;
        return texto;
    }
    if (meta.estado_ocr) return `OCR: ${meta.estado_ocr}`;
    if (meta.estado) {
        const texto = String(meta.estado).trim();
        return meta.simulado ? `Simulación académica · ${texto} (sin aprobación institucional)` : texto;
    }
    if (meta.verificacion) return `Verificación: ${meta.verificacion} (sin aprobación institucional declarada)`;
    return meta.simulado ? "Simulación académica · Sin aprobación institucional" : "Sin aprobación institucional declarada";
}
let documentosDisponibles = [];
async function cargarDocumentos() {
    const estado = document.getElementById("estado-documentos");
    const boton = document.getElementById("recargar-documentos"); boton.disabled = true;
    estado.textContent = "Consultando el inventario documental…";
    document.getElementById("lista-documentos").setAttribute("aria-busy", "true");
    try {
        const respuesta = await fetch("/api/documentos", { credentials: "same-origin", cache: "no-store" });
        const datos = await leerJsonSeguro(respuesta);
        if (!respuesta.ok) throw new Error(datos.error || `No se pudo consultar el inventario (HTTP ${respuesta.status}).`);
        documentosDisponibles = datos.documentos || [];
        document.getElementById("total-documentos").textContent = documentosDisponibles.length;
        document.getElementById("alcance-documentos").textContent = "Fuentes del inventario disponible";
        document.getElementById("estado-base").textContent = "Disponible";
        document.getElementById("detalle-base").textContent = `PostgreSQL (${documentosDisponibles.length} documentos)`;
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
            const estado = document.createElement("p"); estado.textContent = estadoDocumental(meta); tarjeta.appendChild(estado);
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
    document.getElementById("tab-resultados").hidden = (!agente && !ultimoResultado) || vista === "resultados";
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
