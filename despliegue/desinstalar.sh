#!/usr/bin/env bash
# Elimina la aplicacion del VPS (servicio, sitio nginx, codigo y usuario). No toca otros sitios.
set -euo pipefail
systemctl disable --now acif104 2>/dev/null || true
rm -f /etc/systemd/system/acif104.service /etc/nginx/sites-enabled/acif104 /etc/nginx/sites-available/acif104
systemctl daemon-reload
systemctl reload nginx || true
rm -rf /opt/acif104_s9_equipo1
userdel acif104 2>/dev/null || true
echo "Aplicacion eliminada."
