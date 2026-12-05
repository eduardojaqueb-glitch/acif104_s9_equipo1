# Frontend — interfaz web

HTML, CSS y JavaScript sin frameworks ni dependencias externas (`index.html`, `estilos.css`, `app.js`).
Consume la API en la ruta relativa `/api`, por lo que debe servirse desde el mismo dominio que la API
(en producción, nginx entrega esta carpeta y reenvía `/api` a Gunicorn).

## Pestañas
- **Inicio:** qué hace el sistema, para qué sirve y cómo leer los resultados.
- **Predictor:** formulario con ejemplos precargados; muestra probabilidad calibrada (dona), zona de auditoría
  (héroe probable / zona incierta / villano probable), una frase que resume qué rasgo pesó más, las barras SHAP por
  variable y botones para indicar la alineación real (retroalimentación).
- **Monitoreo:** indicadores de uso, predicciones por día, distribución por zona, latencia, deriva de faltantes y alertas.
- **Sobre el modelo:** métricas en datos no vistos, calibración, umbrales, limitaciones y uso responsable.

## Probar localmente
Desde la raíz del repositorio: `SERVIR_FRONTEND=1 PORT=5000 python backend/app.py` y abrir http://127.0.0.1:5000.
