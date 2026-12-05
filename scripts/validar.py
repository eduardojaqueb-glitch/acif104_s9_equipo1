"""
Validación cruzada repetida (5 pliegues x 3 repeticiones) de los modelos de aprendizaje automático
y prueba t pareada corregida (Nadeau y Bengio, 2003) contra el mejor modelo.

Uso:  python scripts/validar.py [--config modelos/config_modelo.json] [--salida docs/tablas/validacion_scripts.csv]
Los hiperparámetros de cada modelo se leen de la configuración exportada por el notebook (ajuste en la
primera repetición); aquí solo se re-evalúan en las 15 particiones para comprobar que los resultados son reproducibles.
Las redes neuronales (Keras) se validan en el notebook porque requieren TensorFlow.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import clone
from sklearn.model_selection import RepeatedStratifiedKFold

import comun as C


def t_pareada_corregida(a, b, n_entren, n_valid):
    d = np.asarray(a) - np.asarray(b)
    k = len(d)
    var = np.var(d, ddof=1)
    if var == 0:
        return 0.0, 1.0
    t = d.mean() / np.sqrt((1 / k + n_valid / n_entren) * var)
    return float(t), float(2 * stats.t.sf(abs(t), df=k - 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(C.RAIZ / "modelos" / "config_modelo.json"))
    ap.add_argument("--salida", default=str(C.RAIZ / "docs" / "tablas" / "validacion_scripts.csv"))
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    X, y = C.cargar_datos()
    X_tr, _, y_tr, _ = C.particion(X, y)
    cv = list(RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=C.SEMILLA).split(X_tr, y_tr))
    pesos = cfg.get("estrategia_balanceo", "Pesos de clase") == "Pesos de clase"

    filas, f1_por_modelo = [], {}
    for nombre, params in cfg["hiperparametros_ml"].items():
        f1s = []
        for k, (itr, iva) in enumerate(cv):
            prep = C.crear_preprocesador().fit(X_tr.iloc[itr])
            mod = C.crear_modelo(nombre, params, pesos_clase=pesos)
            mod.fit(prep.transform(X_tr.iloc[itr]), y_tr[itr])
            m = C.metricas(y_tr[iva], C.puntaje(mod, prep.transform(X_tr.iloc[iva])))
            f1s.append(m["F1"])
            filas.append({"Modelo": nombre, "Partición": k, **m})
        f1_por_modelo[nombre] = f1s
        print(f"{nombre:22s} F1 = {np.mean(f1s):.4f} ± {np.std(f1s, ddof=1):.4f}")

    tabla = pd.DataFrame(filas)
    resumen = tabla.groupby("Modelo")[C.METRICAS].agg(["mean", "std"]).round(4)
    lider = max(f1_por_modelo, key=lambda m: np.mean(f1_por_modelo[m]))
    n_valid = len(cv[0][1]); n_entren = len(cv[0][0])
    print(f"\nLíder por F1: {lider}")
    for m, f in f1_por_modelo.items():
        if m != lider:
            t, p = t_pareada_corregida(f1_por_modelo[lider], f, n_entren, n_valid)
            print(f"  {lider} vs {m}: t = {t:.2f}, p = {p:.4f} {'(diferencia significativa)' if p < 0.05 else '(empate estadístico)'}")
    Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
    resumen.to_csv(a.salida, encoding="utf-8-sig")
    print("Resumen guardado en", a.salida)


if __name__ == "__main__":
    main()
