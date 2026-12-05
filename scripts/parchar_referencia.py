"""
Recalcula la referencia de monitoreo de un paquete exportado por el notebook para que use la misma regla de
decisión que la API (probabilidad calibrada >= umbral F1). El notebook v3.0 guardaba la proporción de "bueno"
predicha con umbral 0,5 sin calibrar, lo que generaba falsas alertas de deriva.

Uso:  python scripts/parchar_referencia.py [--modelo modelos/app_modelo.joblib]
"""
import argparse

import joblib
import numpy as np

import comun as C

ap = argparse.ArgumentParser()
ap.add_argument("--modelo", default=str(C.RAIZ / "modelos" / "app_modelo.joblib"))
a = ap.parse_args()
pq = joblib.load(a.modelo)
X, y = C.cargar_datos()
_, X_te, _, _ = C.particion(X, y)
p = C.aplicar_calibracion(pq["calibracion"], C.puntaje(pq["modelo"], pq["prep"].transform(X_te[pq["variables"]])))
antes = pq["referencia"]["prop_buenos_predicha_prueba"]
pq["referencia"]["prop_buenos_predicha_prueba"] = float(np.mean(p >= pq.get("umbral", 0.5)))
joblib.dump(pq, a.modelo)
print(f"Proporción de 'bueno' predicha en prueba: {antes:.4f} -> {pq['referencia']['prop_buenos_predicha_prueba']:.4f}")
