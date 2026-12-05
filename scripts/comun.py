"""
Funciones compartidas por los scripts de entrenamiento, validación y evaluación.
Replican exactamente los pasos del notebook notebooks/acif104_s9_equipo1.ipynb (secciones 2, 4 y 10b)
para que el modelo pueda reconstruirse sin abrir Colab.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, f1_score, precision_score, recall_score,
                             roc_auc_score, brier_score_loss)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

RAIZ = Path(__file__).resolve().parent.parent
CSV = RAIZ / "datos" / "dc-wikia-data.csv"
SEMILLA = 42
CAT = ["ID", "EYE", "HAIR", "SEX", "ALIVE"]          # GSM se excluye por > 90 % de faltantes
NUM = ["APPEARANCES", "YEAR"]
METRICAS = ["Exactitud", "Precisión", "Recall", "F1", "ROC-AUC"]
CLASES = {"Regresión logística": LogisticRegression, "Árbol de decisión": DecisionTreeClassifier,
          "Random forest": RandomForestClassifier, "SVM (RBF)": SVC,
          "Gradient boosting": HistGradientBoostingClassifier}


def cargar_datos():
    """Lee el CSV, deja solo personajes buenos o malos y devuelve X, y (1 = bueno)."""
    df = pd.read_csv(CSV)
    datos = df[df["ALIGN"].isin(["Good Characters", "Bad Characters"])].copy()
    y = (datos["ALIGN"] == "Good Characters").astype(int).values
    return datos[CAT + NUM].copy(), y


def particion(X, y):
    """Partición estratificada 70/30 con la misma semilla del notebook."""
    return train_test_split(X, y, test_size=0.30, stratify=y, random_state=SEMILLA)


def crear_preprocesador():
    """log1p + mediana + indicador + escalado en numéricas; 'Faltante' + one-hot (min_frequency=10) en categóricas."""
    apar = Pipeline([("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
                     ("imp", SimpleImputer(strategy="median", add_indicator=True)),
                     ("esc", StandardScaler())])
    anio = Pipeline([("imp", SimpleImputer(strategy="median", add_indicator=True)), ("esc", StandardScaler())])
    cat = Pipeline([("imp", SimpleImputer(strategy="constant", fill_value="Faltante")),
                    ("ohe", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=10, sparse_output=False))])
    return ColumnTransformer([("apar", apar, ["APPEARANCES"]), ("num", anio, ["YEAR"]), ("cat", cat, CAT)])


def crear_modelo(nombre, params, pesos_clase=True, semilla=SEMILLA):
    """Instancia el clasificador con sus hiperparámetros; 'pesos de clase' = class_weight='balanced'."""
    Clase = CLASES[nombre]
    p = dict(params)
    if "random_state" in Clase().get_params():
        p.setdefault("random_state", semilla)
    if pesos_clase and "class_weight" in Clase().get_params():
        p["class_weight"] = "balanced"
    return Clase(**p)


def puntaje(modelo, Xp):
    """Probabilidad de 'bueno' (SVM: sigmoide de la función de decisión)."""
    if hasattr(modelo, "predict_proba") and not isinstance(modelo, SVC):
        return modelo.predict_proba(Xp)[:, 1]
    return 1 / (1 + np.exp(-modelo.decision_function(Xp)))


def metricas(y, p, umbral=0.5):
    pred = (np.asarray(p) >= umbral).astype(int)
    return {"Exactitud": accuracy_score(y, pred), "Precisión": precision_score(y, pred, zero_division=0),
            "Recall": recall_score(y, pred), "F1": f1_score(y, pred), "ROC-AUC": roc_auc_score(y, p)}


def ece(y, p, bins=10):
    """Error de calibración esperado."""
    y, p = np.asarray(y), np.asarray(p)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    return float(sum((idx == b).mean() * abs(y[idx == b].mean() - p[idx == b].mean())
                     for b in range(bins) if (idx == b).any()))


def _logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def ajustar_calibracion(tipo, p, y):
    """Devuelve la calibración como diccionario de parámetros (el mismo formato que lee backend/app.py)."""
    if tipo == "platt":
        lr = LogisticRegression().fit(_logit(p), y)
        return {"tipo": "platt", "coef": float(lr.coef_[0][0]), "intercepto": float(lr.intercept_[0])}
    if tipo == "isotonica":
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(p, y)
        return {"tipo": "isotonica", "x": iso.X_thresholds_.tolist(), "y": iso.y_thresholds_.tolist()}
    return {"tipo": "ninguna"}


def aplicar_calibracion(cal, p):
    p = np.asarray(p, dtype=float)
    if cal["tipo"] == "platt":
        return 1 / (1 + np.exp(-(cal["coef"] * _logit(p).ravel() + cal["intercepto"])))
    if cal["tipo"] == "isotonica":
        return np.interp(p, cal["x"], cal["y"])
    return p


GRILLA_UMBRAL = np.round(np.arange(0.20, 0.81, 0.01), 2)


def umbrales(p, y, prec=0.75):
    """Umbral que maximiza F1 y umbrales de las zonas de auditoría (precisión >= 75 % y >= 30 casos)."""
    y = np.asarray(y)
    u = float(GRILLA_UMBRAL[int(np.argmax([f1_score(y, (p >= t).astype(int)) for t in GRILLA_UMBRAL]))])
    alto = next((float(t) for t in GRILLA_UMBRAL if (p >= t).sum() >= 30 and y[p >= t].mean() >= prec), None)
    bajo = next((float(t) for t in GRILLA_UMBRAL[::-1] if (p <= t).sum() >= 30 and (1 - y[p <= t]).mean() >= prec), None)
    return u, alto, bajo
