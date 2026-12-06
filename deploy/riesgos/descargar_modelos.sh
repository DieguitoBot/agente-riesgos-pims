#!/usr/bin/env bash
# Operación MANUAL. No la llama Compose, Dockerfile, healthcheck ni el servidor.
set -euo pipefail
if [[ ${1:-} != --descargar-modelos || $# != 2 ]]; then
  echo 'Uso: bash descargar_modelos.sh --descargar-modelos /ruta/privada/compose.env' >&2
  exit 2
fi
directorio=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
comando=(docker compose --env-file "$2" -f "$directorio/compose.yaml")
contenedor=$("${comando[@]}" ps -q ollama-riesgos)
if [[ -z "$contenedor" ]]; then
  echo 'Inicia y verifica primero Ollama en su red interna, con el volumen preparado.' >&2
  exit 1
fi
red="riesgos-modelos-egress-$(date +%s)-$$"
creada=0
conectada=0
limpiar() {
  if [[ $conectada == 1 ]]; then
    if ! docker network disconnect "$red" "$contenedor" >/dev/null; then
      echo "ERROR: no se pudo retirar la salida temporal $red; administración debe aislar Ollama antes de continuar." >&2
      return 1
    fi
    conectada=0
  fi
  if [[ $creada == 1 ]]; then
    docker network rm "$red" >/dev/null
  fi
}
trap limpiar EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
docker network create "$red" >/dev/null
creada=1
# No conecta pims_backend ni publica puertos. Requiere Docker con gw-priority.
docker network connect --gw-priority 1 "$red" "$contenedor"
conectada=1
for modelo in qwen3.5:4b-q4_K_M embeddinggemma:latest; do
  "${comando[@]}" exec -T ollama-riesgos ollama pull "$modelo"
done
"${comando[@]}" exec -T ollama-riesgos ollama list
echo 'Descarga terminada; se retirará la conectividad saliente temporal.'
