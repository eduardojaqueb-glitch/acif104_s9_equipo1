# Modelos

| Archivo | Descripción |
|---|---|
| `app_modelo.joblib` | Paquete que carga la API: preprocesador, modelo, calibración (parámetros), umbral F1, umbrales de auditoría, referencia para deriva, métricas de prueba, fondo SHAP y versiones |
| `config_modelo.json` | Modelo desplegado, estrategia de balanceo e hiperparámetros elegidos en el notebook (usado por los scripts) |
| `versiones_entorno.txt` | Versiones exactas de las bibliotecas con que se entrenó |

**Versión del modelo:** v3.0 (fase 3). Cambios respecto de v2: validación repetida 5x3, gradient boosting,
calibración de probabilidades y zonas de auditoría. El modelo desplegado es el mejor de aprendizaje automático
clásico (basado en árboles) para usar SHAP exacto (TreeExplainer) con baja latencia; la comparación completa con las
redes profundas está en el notebook y en el informe.

**Modelo desplegado:** Random forest (300 árboles, profundidad máxima 10, sin balanceo), calibración de Platt,
umbral F1 = 0,32 y zonas de auditoría: héroe probable si p ≥ 0,59, villano probable si p ≤ 0,32.
Prueba (30 %, n = 1.719): exactitud 0,692, F1 0,671 y ROC-AUC 0,742 con umbral 0,5; F1 0,695 con el umbral calibrado.
`python scripts/entrenar.py` reproduce exactamente estas cifras y los parámetros de calibración.

`referencia_monitoreo.json` corrige un valor de referencia del paquete (proporción de "bueno" predicha en prueba con la
misma regla de decisión que la API: 0,7283) sin volver a serializar el modelo.
