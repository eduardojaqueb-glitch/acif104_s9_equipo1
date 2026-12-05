# acif104_s9_equipo1 — ¿Héroe o villano? Auditoría de estereotipos en personajes de DC

Proyecto de la asignatura **ACIF104 Aprendizaje de máquinas** (UNAB Online), fase 3.
Autor: Eduardo Jaque (equipo 1). Profesor: Omar Iván Salinas Silva.

El sistema clasifica a un personaje de DC como **bueno** o **malo** a partir de rasgos descriptivos
(identidad, ojos, pelo, sexo, estado vital, apariciones y año de debut) y **explica** cada predicción con
SHAP. El objetivo no es predecir la trama, sino **auditar** cuánto de la alineación de un personaje se
deja adivinar solo por su apariencia y documentación en la wiki (sesgo de representación).

- **Aplicación en línea (temporal):** http://189.24.36.148/
- **Datos:** `dc-wikia-data.csv` de FiveThirtyEight (licencia CC BY 4.0).

## Estructura

| Carpeta | Contenido |
|---|---|
| `datos/` | Dataset original sin modificar |
| `notebooks/` | Notebook de la fase 3 (ejecutado en Colab) y notebook de la fase 2 |
| `scripts/` | Scripts reproducibles: `entrenar.py`, `validar.py`, `evaluar.py`, `prueba_carga.py` |
| `modelos/` | Modelo desplegado (`app_modelo.joblib`), configuración y versiones del entorno |
| `backend/` | API REST (Flask + Gunicorn + SQLite) |
| `frontend/` | Interfaz web (HTML, CSS y JavaScript sin dependencias) |
| `despliegue/` | Instalación en VPS Ubuntu: nginx, systemd, firewall |
| `docs/` | Figuras, tablas y evidencias (balanceo, métricas, comparaciones, prueba de carga, capturas) |

## Arquitectura

```
Navegador ──HTTP:80──> nginx ──/ ────────> frontend/ (archivos estáticos)
                          └──/api/* ──> Gunicorn (3 procesos x 2 hilos) ──> backend/app.py
                                                                   ├─ modelos/app_modelo.joblib
                                                                   └─ backend/datos_uso/monitoreo.db (SQLite WAL)
```
nginx limita a 10 solicitudes por segundo por IP en `/api/predecir` y rechaza cuerpos mayores a 16 KB.

## Requisitos

- Python 3.13 (la misma versión que usó Colab para entrenar; ver `despliegue/python_version.txt`).
- Dependencias fijadas en `backend/requirements.txt` (scikit-learn debe coincidir con `modelos/versiones_entorno.txt`).
- Para el notebook: Google Colab (TensorFlow, imbalanced-learn y SHAP vienen o se instalan en la primera celda).

## Ejecución local (desarrollo)

```bash
git clone https://github.com/eduardojaqueb-glitch/acif104_s9_equipo1.git
cd acif104_s9_equipo1
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
SERVIR_FRONTEND=1 PORT=5000 python backend/app.py      # API + interfaz en http://127.0.0.1:5000
```

Variables de entorno opcionales: `MODELO_PATH` (ruta del modelo), `BD_PATH` (ruta de la base SQLite),
`PORT` (puerto de desarrollo) y `SERVIR_FRONTEND=1` (Flask entrega también la interfaz; en producción lo hace nginx).

## Reproducir el modelo

```bash
python scripts/validar.py     # validación cruzada repetida 5x3 + prueba t pareada corregida (modelos ML)
python scripts/entrenar.py    # calibración, umbrales y exportación de modelos/app_modelo.joblib
python scripts/evaluar.py     # métricas en el 30 % de prueba no visto
```
El flujo completo (análisis exploratorio, 6 modelos ML + 3 redes profundas, 4 técnicas de balanceo, refinamiento,
calibración y SHAP) está en `notebooks/acif104_s9_equipo1.ipynb` (abrir en Colab y ejecutar todo).

## Despliegue en el VPS

En la terminal del VPS (como root):
```bash
curl -fsSL https://raw.githubusercontent.com/eduardojaqueb-glitch/acif104_s9_equipo1/main/despliegue/instalar.sh | bash
```
Detalles en `despliegue/README.md`. Para retirar la aplicación: `bash /opt/acif104_s9_equipo1/despliegue/desinstalar.sh`.

## Pruebas de carga y seguridad

```bash
python3 scripts/prueba_carga.py capacidad --url http://127.0.0.1:8000 --usuarios 20 --solicitudes 600
python3 scripts/prueba_carga.py abuso --url http://127.0.0.1 --solicitudes 100
```
Resultados en `docs/prueba_carga/`.

## Uso responsable

Las predicciones reflejan asociaciones presentes en la documentación de la wiki, no causas: que un rasgo
"empuje" hacia villano significa que así está representado en los datos, no que lo determine. La aplicación
no recibe datos personales y solo registra los rasgos del personaje consultado.
