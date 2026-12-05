"""
Evalúa un paquete exportado (modelos/app_modelo.joblib) en el 30 % de prueba que el modelo no vio
y compara con las métricas guardadas dentro del paquete (comprobación de reproducibilidad).

Uso:  python scripts/evaluar.py [--modelo modelos/app_modelo.joblib]
"""
import argparse

import joblib
import numpy as np
from sklearn.metrics import confusion_matrix

import comun as C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=str(C.RAIZ / "modelos" / "app_modelo.joblib"))
    a = ap.parse_args()
    pq = joblib.load(a.modelo)
    X, y = C.cargar_datos()
    _, X_te, _, y_te = C.particion(X, y)
    p = C.puntaje(pq["modelo"], pq["prep"].transform(X_te[pq["variables"]]))
    p_cal = C.aplicar_calibracion(pq["calibracion"], p)
    m = C.metricas(y_te, p)
    print(f"Modelo: {pq['nombre_modelo']} | registros de prueba: {len(y_te)}")
    print(f"{'Métrica':14s}{'Obtenida':>10s}{'En paquete':>12s}")
    for k in C.METRICAS:
        print(f"{k:14s}{m[k]:10.4f}{pq['metricas_prueba'].get(k, float('nan')):12.4f}")
    u = pq.get("umbral", 0.5)
    print(f"\nCon calibración ({pq['calibracion']['tipo']}) y umbral {u}:")
    print({k: round(v, 4) for k, v in C.metricas(y_te, p_cal, u).items()}, "| ECE", round(C.ece(y_te, p_cal), 4))
    print("Matriz de confusión [[VN FP] [FN VP]]:\n", confusion_matrix(y_te, (p_cal >= u).astype(int)))
    if pq.get("umbral_heroe") is not None:
        z = np.where(p_cal >= pq["umbral_heroe"], "Héroe probable",
                     np.where(p_cal <= pq["umbral_villano"], "Villano probable", "Zona incierta"))
        for nombre in ("Héroe probable", "Zona incierta", "Villano probable"):
            s = z == nombre
            print(f"  {nombre:17s} n = {s.sum():4d}  % buenos reales = {100 * y_te[s].mean() if s.any() else float('nan'):.1f}")


if __name__ == "__main__":
    main()
