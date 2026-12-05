"""
Entrena el modelo que usa la aplicación y lo exporta en modelos/app_modelo.joblib.

Pasos (idénticos al notebook): partición 70/30 -> predicciones fuera de pliegue en 5 pliegues para
elegir la calibración (Brier) y los umbrales -> ajuste final con todo el 70 % -> exportación del paquete
(preprocesador, modelo, calibración, umbrales, referencia para deriva, métricas de prueba y versiones).

Uso:  python scripts/entrenar.py [--config modelos/config_modelo.json] [--salida modelos/app_modelo.joblib]
"""
import argparse
import json
import platform
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold

import comun as C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(C.RAIZ / "modelos" / "config_modelo.json"))
    ap.add_argument("--salida", default=str(C.RAIZ / "modelos" / "app_modelo.joblib"))
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    nombre = cfg["modelo_app"]
    params = cfg["hiperparametros_ml"][nombre]
    pesos = cfg.get("estrategia_balanceo", "Pesos de clase") == "Pesos de clase"

    X, y = C.cargar_datos()
    X_tr, X_te, y_tr, y_te = C.particion(X, y)

    # 1) Predicciones fuera de pliegue (primera repetición, 5 pliegues)
    oof = np.zeros(len(y_tr))
    pliegues = list(RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=C.SEMILLA).split(X_tr, y_tr))[:5]
    for itr, iva in pliegues:   # mismos 5 pliegues de ajuste que el notebook (primera repetición)
        prep = C.crear_preprocesador().fit(X_tr.iloc[itr])
        mod = C.crear_modelo(nombre, params, pesos).fit(prep.transform(X_tr.iloc[itr]), y_tr[itr])
        oof[iva] = C.puntaje(mod, prep.transform(X_tr.iloc[iva]))

    # 2) Calibración: se elige la de menor Brier en validación cruzada sobre las predicciones OOF
    brier = {}
    for tipo in ("ninguna", "platt", "isotonica"):
        b = []
        for i, j in StratifiedKFold(5, shuffle=True, random_state=C.SEMILLA).split(oof.reshape(-1, 1), y_tr):
            cal = C.ajustar_calibracion(tipo, oof[i], y_tr[i])
            b.append(brier_score_loss(y_tr[j], C.aplicar_calibracion(cal, oof[j])))
        brier[tipo] = float(np.mean(b))
    tipo = min(brier, key=brier.get)
    cal = C.ajustar_calibracion(tipo, oof, y_tr)
    p_oof = C.aplicar_calibracion(cal, oof)
    umbral, alto, bajo = C.umbrales(p_oof, y_tr)
    print(f"Calibración: {tipo} (Brier {brier}) | umbral F1 {umbral} | héroe ≥ {alto} | villano ≤ {bajo}")

    # 3) Ajuste final con todo el 70 % y evaluación en el 30 % no visto
    prep = C.crear_preprocesador().fit(X_tr)
    Xtr_p = prep.transform(X_tr)
    mod = C.crear_modelo(nombre, params, pesos).fit(Xtr_p, y_tr)
    p_te = C.puntaje(mod, prep.transform(X_te))
    p_te_cal = C.aplicar_calibracion(cal, p_te)
    m = C.metricas(y_te, p_te)
    m_cal = {**C.metricas(y_te, p_te_cal, umbral), "Brier": brier_score_loss(y_te, p_te_cal), "ECE": C.ece(y_te, p_te_cal)}
    print("Prueba (umbral 0,5):", {k: round(v, 4) for k, v in m.items()})
    print("Prueba calibrada (umbral F1):", {k: round(v, 4) for k, v in m_cal.items()})

    rng = np.random.default_rng(C.SEMILLA)
    paquete = {
        "nombre_modelo": nombre, "prep": prep, "modelo": mod,
        "variables": C.CAT + C.NUM, "categoricas": C.CAT, "numericas": C.NUM,
        "opciones": {c: sorted(X_tr[c].dropna().unique().tolist()) for c in C.CAT},
        "referencia": {
            "faltantes_pct": {c: round(float(100 * X_tr[c].isna().mean()), 2) for c in C.CAT + C.NUM},
            "mediana_log_apariciones": float(np.log1p(X_tr["APPEARANCES"]).median()),
            "mediana_anio": float(X_tr["YEAR"].median()),
            "prop_buenos_predicha_prueba": float(np.mean(p_te_cal >= umbral)),   # misma regla que usa la API
            "moda": {c: X_tr[c].mode().iloc[0] for c in C.CAT}},
        "metricas_prueba": {k: float(v) for k, v in m.items()},
        "calibracion": cal, "umbral": umbral, "umbral_heroe": alto, "umbral_villano": bajo,
        "metricas_prueba_calibrado": {k: float(v) for k, v in m_cal.items()},
        "fondo_shap": Xtr_p[rng.choice(len(Xtr_p), 100, replace=False)],
        "nombres_columnas": [n.split("__", 1)[-1] for n in prep.get_feature_names_out()],
        "versiones": {"scikit_learn": sklearn.__version__, "numpy": np.__version__,
                      "pandas": __import__("pandas").__version__, "python": platform.python_version(),
                      "origen": "scripts/entrenar.py"},
    }
    joblib.dump(paquete, a.salida)
    print("Paquete exportado en", a.salida)


if __name__ == "__main__":
    main()
