# Scripts

Ejecutar desde la raíz del repositorio con el entorno de `backend/requirements.txt` activo.

| Script | Qué hace | Salida |
|---|---|---|
| `comun.py` | Carga de datos, partición 70/30 (semilla 42), preprocesador, modelos, métricas, calibración y umbrales | — |
| `validar.py` | Validación cruzada repetida 5x3 de los 5 modelos ML con los hiperparámetros de `modelos/config_modelo.json` y prueba t pareada corregida contra el líder | `docs/tablas/validacion_scripts.csv` |
| `entrenar.py` | Predicciones fuera de pliegue, elección de calibración (Brier), umbrales F1 y de auditoría, ajuste final y exportación | `modelos/app_modelo.joblib` |
| `evaluar.py` | Métricas en el 30 % de prueba no visto, matriz de confusión y zonas de auditoría | consola |
| `prueba_carga.py` | Prueba de capacidad (RNF3) y de abuso (RNF4) de la API | JSON por consola |

Las redes profundas (MLP, red con embeddings y ResNet tabular) y SMOTE-NC se validan en el notebook porque
requieren TensorFlow e imbalanced-learn.
