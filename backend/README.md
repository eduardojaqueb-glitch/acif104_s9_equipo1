# Backend — API REST

Aplicación Flask (`app.py`) servida por Gunicorn (`gunicorn.conf.py`). Solo entrega JSON bajo `/api`.

## Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/salud` | Estado, modelo cargado, método de explicación y versiones |
| GET | `/api/opciones` | Valores válidos del formulario, métricas de prueba y umbrales |
| POST | `/api/predecir` | Probabilidad calibrada, clase, zona de auditoría, aporte SHAP por variable y latencia |
| POST | `/api/retroalimentacion` | Registra la alineación real (`{"id": ..., "real": "bueno"|"malo"}`) |
| GET | `/api/monitoreo` | Volumen diario, zonas, latencia p95, deriva de faltantes, exactitud en uso y alertas |

Ejemplo:
```bash
curl -X POST http://127.0.0.1:8000/api/predecir -H "Content-Type: application/json" \
     -d '{"ID":"Secret Identity","EYE":"Red Eyes","SEX":"Male Characters","ALIVE":"Living Characters","APPEARANCES":40,"YEAR":1985}'
```

## Validación y seguridad
- Solo acepta un objeto JSON; cada campo categórico debe estar en la lista blanca del modelo y los numéricos en rango
  (APPEARANCES 0–5000, YEAR 1935–2030). Errores -> 400 con mensaje; cuerpo > 16 KB -> 413.
- No hay datos personales: se registran solo los rasgos del personaje, la predicción y la latencia.
- El límite de solicitudes por IP lo aplica nginx (429).

## Monitoreo
Registro en SQLite (`datos_uso/monitoreo.db`, modo WAL para varios procesos). Tablas `predicciones` y
`retroalimentacion`. Alertas cuando hay al menos 30 registros y: el % de faltantes de una variable se aleja más de
15 puntos del entrenamiento, la proporción de "bueno" predicha se aleja más de 20 puntos de la observada en prueba con el mismo umbral, o la exactitud
con retroalimentación cae más de 10 puntos bajo la de prueba.

## Ejecutar
```bash
pip install -r requirements.txt
gunicorn -c gunicorn.conf.py app:app                  # producción (127.0.0.1:8000)
SERVIR_FRONTEND=1 PORT=5000 python app.py             # desarrollo, con la interfaz incluida
```
