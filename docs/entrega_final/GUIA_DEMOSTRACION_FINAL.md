# Demostración académica final en Ubuntu

Preparación comprobada el 29 de noviembre de 2026, sobre `origin/main`
`9a408f5f6b7c`. Los servicios de esta sesión quedan disponibles en:

- Agente: <http://127.0.0.1:8180>.
- pgAdmin: <http://127.0.0.1:5050>.

## Inicio sin duplicar procesos

Abrir una terminal y entrar en el directorio real:

```bash
cd /home/diego/AudiFInal/agente-riesgos-pims/agente_riesgos_pims_v3
```

1. **PostgreSQL existente.** Esta instalación usa el clúster privado
   `datos/postgres_demo`, puerto 55440 y socket Unix `datos/socket_demo`;
   el PostgreSQL del sistema en 5432 es otro servicio. Comprobar primero:

   ```bash
   pg_isready -h "$PWD/datos/socket_demo" -p 55440 -d pims_riesgos_experimental
   ```

   Si el clúster existente está detenido, el siguiente comando lo inicia sin
   preparar otra base. La condición impide crear un clúster si faltan los datos:

   ```bash
   test -f datos/postgres_demo/PG_VERSION && .venv/bin/python -c 'from scripts.preparar_demo import iniciar_cluster; iniciar_cluster()'
   ```

2. **Ollama.** Comprobar `curl --fail http://127.0.0.1:11434/api/tags`.
   En este equipo ya está activo. Solo si está detenido, usar
   `sudo systemctl start ollama`. Mantener `qwen3.5:4b-q4_K_M` y
   `embeddinggemma`; no descargar ni cambiar modelos durante la demostración.

3. **Flask.** Comprobar
   `curl --fail http://127.0.0.1:8180/api/status`. Si no existe la instancia,
   ejecutar en una terminal dedicada:

   ```bash
   bash iniciar.sh --sin-navegador --port 8180
   ```

   Abrir la dirección anunciada por el lanzador. Si 8180 está ocupado, el
   lanzador busca otro puerto; comprobar primero si el agente ya está abierto.

4. **pgAdmin.** Comprobar `curl --fail --silent --output /dev/null http://127.0.0.1:5050/`.
   Si no responde y 5050 está libre (`ss -ltnp`), ejecutar en otra terminal:

   ```bash
   .venv/bin/python scripts/visualizar_bd.py
   ```

   No instalar nada: pgAdmin **9.10** ya está en `datos/pgadmin/venv`, separado
   de Flask. El lanzador está en `scripts/`, no en la raíz de V3. No ejecutar
   preparaciones, migraciones, indexado ni validadores con `--repetir`.

## Recorrido de sustentación

5. Abrir <http://127.0.0.1:5050> y esperar a que termine la carga. En el
   explorador expandir **PIMS UNSA → PIMS V3 — PostgreSQL → Databases →
   pims_riesgos_experimental → Schemas**. Se conserva la conexión por socket
   Unix y el rol actual. Expandir carpetas con doble clic y plegar el esquema
   anterior si sus nodos desplazan las otras tablas fuera del panel visible.
   El modo local no pide cuenta web ni contraseña maestra;
   si pide contraseña PostgreSQL, usar la credencial local existente sin
   mostrarla en pantalla ni copiarla a la documentación.

6. En **pims_riesgos → Tables**, mostrar `documentos`, `fragmentos` y
   `versiones_documentales`. Abrir Query Tool sobre la base y ejecutar las
   consultas 1–5 de [CONSULTAS_PGADMIN.md](CONSULTAS_PGADMIN.md). Mostrar los diez
   PIMS y sus 254 fragmentos, versiones y cobertura RAG. Evitar abrir las
   columnas `original` y `contenido` de las fuentes privadas.

7. En <http://127.0.0.1:8180>, abrir **04 · Historial y comparación** y
   recuperar la evaluación existente
   `b482a17f-8c39-4365-804f-ac2c2d714289`. Puede abrirse directamente su reporte:
   <http://127.0.0.1:8180/api/experimento/evaluaciones/b482a17f-8c39-4365-804f-ac2c2d714289/reporte?formato=html>.
   Es un análisis histórico de Ollama con datos ficticios, no una generación
   nueva en esta sesión. Mantener P=3, I=4, P×I=12/25, nivel Alto.

8. Mostrar **02 · Resultados**, las referencias verificadas y su aplicación al
   riesgo. Usar los enlaces de cotejo para contrastar documento, versión,
   SHA-256 y localizador con la cita del reporte. La recuperación de una fuente
   no prueba por sí sola que se utilizó: mostrar la cita y la aplicación
   conservadas. La consulta 11 muestra ese uso en las evaluaciones históricas.

9. Abrir **03 · Tratamiento de riesgos**: mostrar medida, verificación,
   referencias, actividades y estado. Los responsables o residuales pendientes
   siguen pendientes. No guardar ediciones durante esta demostración.

10. En pgAdmin, expandir **gestitel_experimental → Tables** y mostrar
    `evaluaciones`, `tratamientos`, `actividades` y `cambios`. Ejecutar las
    consultas 6–10; relacionar el UUID de la evaluación con sus tratamientos y
    actividades. No existe una tabla independiente de riesgos.

11. Descargar el reporte TXT y la tabla CSV desde la interfaz. Abrir **Vista
    de impresión**, revisar los controles y el plan, y usar **Imprimir →
    Guardar como PDF**. El PDF es una impresión del HTML profesional; no es un
    servicio independiente de conversión.

12. Si se requiere mostrar recuperación en vivo sin generar una evaluación,
    ejecutar:

    ```bash
    .venv/bin/python -m rag.probar "TRA-002 bienestar permisos excesivos"
    ```

    Una evaluación nueva solo es necesaria si el jurado la solicita: usar
    datos ficticios en el formulario y mantener el modelo configurado. Esa
    operación genera IA y añade un registro al historial; no ejecutarla para
    sustituir evidencia histórica ni para ajustar cantidades.

## Comprobación rápida reproducible

```bash
.venv/bin/python -m compileall -q -x '(^|/)(\.venv|datos)/' .
.venv/bin/python tests/run_unitarias.py
PIMS_TEST_LECTURA=1 PIMS_TEST_CONSOLIDACION=1 PIMS_TEST_DOCUMENTAL=1 PIMS_TEST_EXPERIMENTO=1 .venv/bin/python -m unittest tests.test_postgres_lectura tests.test_consolidacion.TestNormativaSQLReal tests.test_pims_documental.TestPIMSPostgresReal.test_diez_documentos_con_vectores_y_huella_cotejable tests.test_experimento.TestPersistenciaReal -v
```

El runner unitario es el usado por el workflow. Las pruebas de persistencia
usan datos sintéticos dentro de transacciones que revierten; pueden avanzar
secuencias PostgreSQL, pero no dejan registros. Se excluye expresamente la
prueba documental de migración. Estos comandos no acreditan una ejecución
nueva de GitHub Actions.

No cerrar PostgreSQL ni Ollama. Si se desea terminar las instancias iniciadas
manualmente, usar `Ctrl+C` únicamente en sus terminales de Flask y pgAdmin.
Conservar `.env` y `datos/` privados. El expediente es una simulación académica;
la aplicabilidad, aceptación y verificación de tratamientos requieren revisión
humana y no acreditan certificación institucional.
