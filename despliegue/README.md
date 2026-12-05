# Despliegue en VPS Ubuntu

Probado en un VPS Hostinger KVM 2 con Ubuntu 26.04 LTS. Requiere acceso root y el puerto 80 libre.

## Instalación (un comando)
```bash
curl -fsSL https://raw.githubusercontent.com/eduardojaqueb-glitch/acif104_s9_equipo1/main/despliegue/instalar.sh | bash
```
`instalar.sh` instala nginx, git, curl y ufw; crea el usuario sin privilegios `acif104`; clona el repositorio en
`/opt/acif104_s9_equipo1`; crea un entorno con **uv** usando la versión de Python de `python_version.txt`
(Ubuntu 26.04 trae una versión más nueva, para la que no existen las mismas ruedas de scikit-learn); instala
`backend/requirements.txt`; registra `acif104.service` (Gunicorn) y el sitio `nginx_acif104.conf`; y abre solo los
puertos 22 y 80. Al final consulta `/api/salud`.

## Archivos
| Archivo | Función |
|---|---|
| `instalar.sh` | Instalación y actualización (idempotente) |
| `actualizar.sh` | `git pull` y reinicio |
| `desinstalar.sh` | Retira servicio, sitio, código y usuario |
| `acif104.service` | Unidad systemd con endurecimiento (`ProtectSystem=strict`, `NoNewPrivileges`) |
| `nginx_acif104.conf` | Frontend estático, proxy `/api`, límite 10 sol./s por IP, cuerpo máx. 16 KB, cabeceras de seguridad |
| `python_version.txt` | Versión de Python del entorno de entrenamiento |

## Operación
```bash
systemctl status acif104            # estado del servicio
journalctl -u acif104 -n 50         # registros de Gunicorn
sqlite3 /opt/acif104_s9_equipo1/backend/datos_uso/monitoreo.db "select count(*) from predicciones;"
```
La aplicación usa HTTP porque se sirve por IP de forma temporal; con un dominio se agregaría HTTPS con
`certbot --nginx` (mejora propuesta en el informe).
