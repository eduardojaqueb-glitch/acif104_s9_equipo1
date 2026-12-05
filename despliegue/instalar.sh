#!/usr/bin/env bash
# Instalación completa en un VPS Ubuntu (probado para Ubuntu 24.04/26.04 LTS).
# Uso (como root, en la terminal del VPS):
#   curl -fsSL https://raw.githubusercontent.com/eduardojaqueb-glitch/acif104_s9_equipo1/main/despliegue/instalar.sh | bash
# Qué hace:
#   1) instala nginx, git y curl; 2) crea el usuario de servicio "acif104" (sin shell);
#   3) clona el repositorio en /opt/acif104_s9_equipo1; 4) crea un entorno con uv usando
#      la MISMA versión de Python con la que se entrenó el modelo en Colab (PYTHON_VERSION);
#   5) registra Gunicorn como servicio systemd y nginx como proxy con límite de solicitudes;
#   6) abre solo los puertos 22 y 80 en el firewall (ufw).
# Es idempotente: volver a ejecutarlo actualiza el código (git pull) y reinicia el servicio.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/eduardojaqueb-glitch/acif104_s9_equipo1.git}"
DESTINO="/opt/acif104_s9_equipo1"
USUARIO="acif104"
PYTHON_VERSION="$(cat "${DESTINO}/despliegue/python_version.txt" 2>/dev/null || echo 3.13)"

echo ">> 1/6 Paquetes del sistema"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx git curl ufw ca-certificates >/dev/null

echo ">> 2/6 Usuario de servicio"
id -u "$USUARIO" >/dev/null 2>&1 || useradd --system --home "$DESTINO" --shell /usr/sbin/nologin "$USUARIO"

echo ">> 3/6 Código"
if [ -d "$DESTINO/.git" ]; then
  git -C "$DESTINO" pull --ff-only
else
  git clone --depth 1 "$REPO_URL" "$DESTINO"
fi
PYTHON_VERSION="$(cat "${DESTINO}/despliegue/python_version.txt" 2>/dev/null || echo "$PYTHON_VERSION")"

echo ">> 4/6 Entorno Python ${PYTHON_VERSION} con uv"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh >/dev/null
fi
export UV_PYTHON_INSTALL_DIR=/opt/uv-python
uv python install "$PYTHON_VERSION" >/dev/null
uv venv --python "$PYTHON_VERSION" --allow-existing "$DESTINO/.venv" >/dev/null
uv pip install --python "$DESTINO/.venv/bin/python" -q -r "$DESTINO/backend/requirements.txt"
mkdir -p "$DESTINO/backend/datos_uso"
chown -R "$USUARIO":"$USUARIO" "$DESTINO/backend/datos_uso"
chmod -R o+rX "$DESTINO" /opt/uv-python

echo ">> 5/6 Servicio systemd y nginx"
install -m 644 "$DESTINO/despliegue/acif104.service" /etc/systemd/system/acif104.service
install -m 644 "$DESTINO/despliegue/nginx_acif104.conf" /etc/nginx/sites-available/acif104
ln -sf /etc/nginx/sites-available/acif104 /etc/nginx/sites-enabled/acif104
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl daemon-reload
systemctl enable --now acif104 >/dev/null
systemctl restart acif104
systemctl reload nginx

echo ">> 6/6 Firewall"
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw --force enable >/dev/null

sleep 3
echo ">> Verificación"
curl -fsS http://127.0.0.1/api/salud && echo
IP="$(curl -fsS -4 https://ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')"
echo ">> Listo. Abre http://${IP}/ en el navegador."
