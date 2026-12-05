# Configuración de Gunicorn para producción (VPS de 2 vCPU).
# Varios procesos atienden en paralelo; el registro compartido vive en SQLite (WAL), no en memoria.
bind = "127.0.0.1:8000"
workers = 3              # 2 x núcleos - 1: el modelo y SHAP usan CPU
threads = 2
timeout = 30
preload_app = True       # carga el modelo una vez y lo comparte entre procesos (copy-on-write)
accesslog = "-"
errorlog = "-"
