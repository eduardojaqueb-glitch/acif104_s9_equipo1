"""
API REST del prototipo «¿Héroe o villano?» (ACIF104, fase 3).

Separada del front end: sirve solo JSON bajo /api. En producción nginx entrega el front end
(carpeta frontend/) y reenvía /api a esta API, que corre con Gunicorn (varios procesos).

Cambios respecto de la fase 2:
  * El registro de predicciones y de retroalimentación usa SQLite en modo WAL (antes: CSV local),
    por lo que varios procesos de Gunicorn escriben y leen el mismo registro sin perder datos.
  * La probabilidad que se muestra está calibrada (Platt o isotónica) y la decisión usa el umbral
    y las zonas de auditoría elegidos en el notebook.

Endpoints
  GET  /api/salud              Estado del servicio, modelo, método de explicación y versiones
  GET  /api/opciones           Valores válidos del formulario, métricas de prueba, umbrales
  POST /api/predecir           Probabilidad calibrada, clase, zona de auditoría y aporte SHAP por variable
  POST /api/retroalimentacion  Registra la alineación real de una predicción
  GET  /api/monitoreo          Volumen, latencia, deriva de datos, exactitud en uso y alertas
"""
import os
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from flask import Flask, g, jsonify, request

RAIZ = Path(__file__).resolve().parent.parent
MODELO = Path(os.environ.get("MODELO_PATH", RAIZ / "modelos" / "app_modelo.joblib"))
BD = Path(os.environ.get("BD_PATH", RAIZ / "backend" / "datos_uso" / "monitoreo.db"))
BD.parent.mkdir(parents=True, exist_ok=True)
UMBRAL_DERIVA_PP = 15.0      # alerta si el % de faltantes de una variable se aleja > 15 puntos del entrenamiento
MIN_REGISTROS_ALERTA = 30    # no se generan alertas con menos registros (ruido)

# ------------------------------------------------------------------ modelo
paquete = joblib.load(MODELO)
PREP, MOD = paquete["prep"], paquete["modelo"]
if hasattr(MOD, "n_jobs"):
    MOD.n_jobs = 1      # una sola fila por solicitud: paralelizar dentro del modelo solo agrega latencia
CAT, NUM = paquete["categoricas"], paquete["numericas"]
VARIABLES = paquete["variables"]
OPCIONES = paquete["opciones"]
REF = dict(paquete["referencia"])
# Corrección de la referencia de monitoreo (modelos/referencia_monitoreo.json): el paquete v3.0 guardó la
# proporción de "bueno" predicha con umbral 0,5 sin calibrar; la API decide con probabilidad calibrada >= umbral F1.
_AJUSTE_REF = MODELO.parent / "referencia_monitoreo.json"
if _AJUSTE_REF.exists():
    import json
    REF.update({k: v for k, v in json.loads(_AJUSTE_REF.read_text(encoding="utf-8")).items() if not k.startswith("_")})
COLUMNAS = paquete["nombres_columnas"]
CAL = paquete.get("calibracion", {"tipo": "ninguna"})
UMBRAL = float(paquete.get("umbral", 0.5))
T_HEROE = paquete.get("umbral_heroe")
T_VILLANO = paquete.get("umbral_villano")

try:  # SHAP exacto para modelos de árboles; si no está instalado se usa oclusión
    import shap
    _EXPLICADOR = shap.TreeExplainer(MOD)
    METODO_EXPLICACION = "SHAP (TreeExplainer)"
except Exception:  # noqa: BLE001
    _EXPLICADOR = None
    METODO_EXPLICACION = "Oclusión (respaldo: reemplazo por valor típico)"

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024   # RNF4: solicitudes de más de 16 KB se rechazan


# ------------------------------------------------------------------ base de datos (SQLite WAL)
ESQUEMA = """
CREATE TABLE IF NOT EXISTS predicciones (
    id TEXT PRIMARY KEY, fecha TEXT NOT NULL,
    id_tipo TEXT, eye TEXT, hair TEXT, sex TEXT, alive TEXT, appearances REAL, year REAL,
    prob_modelo REAL, prob_heroe REAL, clase TEXT, zona TEXT, latencia_ms REAL);
CREATE TABLE IF NOT EXISTS retroalimentacion (
    id TEXT PRIMARY KEY, real TEXT NOT NULL, fecha TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_pred_fecha ON predicciones(fecha);
"""
COL_BD = {"ID": "id_tipo", "EYE": "eye", "HAIR": "hair", "SEX": "sex", "ALIVE": "alive",
          "APPEARANCES": "appearances", "YEAR": "year"}


def conexion():
    if "bd" not in g:
        c = sqlite3.connect(BD, timeout=10)
        c.execute("PRAGMA journal_mode=WAL")      # lectores y escritores concurrentes entre procesos
        c.execute("PRAGMA synchronous=NORMAL")
        c.row_factory = sqlite3.Row
        g.bd = c
    return g.bd


@app.teardown_appcontext
def cerrar(_):
    c = g.pop("bd", None)
    if c is not None:
        c.close()


with sqlite3.connect(BD) as _c:
    _c.executescript(ESQUEMA)


# ------------------------------------------------------------------ lógica
def variable_original(col):
    for v in VARIABLES:
        if col == v or col.startswith(v + "_") or col == f"missingindicator_{v}":
            return v
    return col


def prob_modelo(df):
    Z = PREP.transform(df)
    if hasattr(MOD, "predict_proba"):
        return MOD.predict_proba(Z)[:, 1]
    return 1 / (1 + np.exp(-MOD.decision_function(Z)))


def calibrar(p):
    p = np.asarray(p, dtype=float)
    if CAL["tipo"] == "platt":
        z = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
        return 1 / (1 + np.exp(-(CAL["coef"] * z + CAL["intercepto"])))
    if CAL["tipo"] == "isotonica":
        return np.interp(p, CAL["x"], CAL["y"])
    return p


def zona(p):
    if T_HEROE is not None and p >= T_HEROE:
        return "Héroe probable"
    if T_VILLANO is not None and p <= T_VILLANO:
        return "Villano probable"
    return "Zona incierta"


def validar(entrada):
    """Valida contra listas blancas y rangos. Devuelve (DataFrame, errores)."""
    if not isinstance(entrada, dict):
        return None, ["El cuerpo debe ser un objeto JSON"]
    errores, fila = [], {}
    for c in CAT:
        v = entrada.get(c)
        if v in (None, "", "No informado"):
            fila[c] = np.nan
        elif v in OPCIONES[c]:
            fila[c] = v
        else:
            errores.append(f"Valor no válido para {c}")
    for c, (mn, mx) in {"APPEARANCES": (1, 10000), "YEAR": (1935, 2030)}.items():
        v = entrada.get(c)
        if v in (None, ""):
            fila[c] = np.nan
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            errores.append(f"{c} debe ser numérico")
            continue
        if not mn <= v <= mx:
            errores.append(f"{c} debe estar entre {mn} y {mx}")
        fila[c] = v
    if errores:
        return None, errores
    return pd.DataFrame([fila])[VARIABLES], []


def explicar(df, p):
    if _EXPLICADOR is not None:
        vals = _EXPLICADOR(pd.DataFrame(PREP.transform(df), columns=COLUMNAS)).values[0]
        if vals.ndim == 2:
            vals = vals[:, 1]
        contrib = pd.Series(vals, index=COLUMNAS).groupby([variable_original(c) for c in COLUMNAS]).sum()
    else:
        contrib = {}
        for v in VARIABLES:
            alt = df.copy()
            alt[v] = REF["moda"][v] if v in CAT else (np.expm1(REF["mediana_log_apariciones"]) if v == "APPEARANCES" else REF["mediana_anio"])
            contrib[v] = float(p - prob_modelo(alt)[0])
        contrib = pd.Series(contrib)
    contrib = contrib.reindex(VARIABLES).fillna(0.0)
    orden = contrib.abs().sort_values(ascending=False).index
    return [{"variable": v, "aporte": round(float(contrib[v]), 4)} for v in orden]


def ahora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ endpoints
@app.get("/api/salud")
def salud():
    n = conexion().execute("SELECT COUNT(*) FROM predicciones").fetchone()[0]
    return jsonify({"estado": "ok", "modelo": paquete["nombre_modelo"], "explicacion": METODO_EXPLICACION,
                    "calibracion": CAL["tipo"], "predicciones_registradas": n,
                    "versiones_entrenamiento": paquete.get("versiones", {})})


@app.get("/api/opciones")
def opciones():
    return jsonify({"opciones": OPCIONES, "modelo": paquete["nombre_modelo"],
                    "metricas_prueba": paquete.get("metricas_prueba_calibrado", paquete["metricas_prueba"]),
                    "explicacion": METODO_EXPLICACION, "calibracion": CAL["tipo"],
                    "umbral": UMBRAL, "umbral_heroe": T_HEROE, "umbral_villano": T_VILLANO})


@app.post("/api/predecir")
def predecir():
    t0 = time.perf_counter()
    df, errores = validar(request.get_json(silent=True) or {})
    if errores:
        return jsonify({"errores": errores}), 400
    p_mod = float(prob_modelo(df)[0])
    p = float(calibrar([p_mod])[0])
    clase = "Héroe" if p >= UMBRAL else "Villano"
    z = zona(p)
    explicacion = explicar(df, p_mod)
    latencia = (time.perf_counter() - t0) * 1000
    pid = uuid.uuid4().hex[:12]
    fila = df.iloc[0]
    c = conexion()
    c.execute("INSERT INTO predicciones VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (pid, ahora(), *[None if pd.isna(fila[v]) else (float(fila[v]) if v in NUM else str(fila[v])) for v in
                               ["ID", "EYE", "HAIR", "SEX", "ALIVE", "APPEARANCES", "YEAR"]],
               round(p_mod, 4), round(p, 4), clase, z, round(latencia, 1)))
    c.commit()
    return jsonify({"id": pid, "prob_heroe": round(p, 4), "prob_modelo": round(p_mod, 4), "clase": clase, "zona": z,
                    "umbral": UMBRAL, "explicacion": explicacion, "metodo_explicacion": METODO_EXPLICACION,
                    "modelo": paquete["nombre_modelo"], "latencia_ms": round(latencia, 1)})


@app.post("/api/retroalimentacion")
def retroalimentacion():
    d = request.get_json(silent=True) or {}
    if d.get("real") not in ("Héroe", "Villano") or not str(d.get("id", "")).isalnum():
        return jsonify({"error": "Se requiere id y real = 'Héroe' o 'Villano'"}), 400
    c = conexion()
    if c.execute("SELECT 1 FROM predicciones WHERE id = ?", (d["id"],)).fetchone() is None:
        return jsonify({"error": "id de predicción desconocido"}), 404
    c.execute("INSERT OR REPLACE INTO retroalimentacion VALUES (?,?,?)", (d["id"], d["real"], ahora()))
    c.commit()
    return jsonify({"ok": True})


@app.get("/api/monitoreo")
def monitoreo():
    c = conexion()
    log = pd.read_sql_query("SELECT * FROM predicciones ORDER BY fecha", c)
    base = {"metricas_prueba": paquete.get("metricas_prueba_calibrado", paquete["metricas_prueba"]),
            "referencia": {"mediana_log_apariciones": round(REF["mediana_log_apariciones"], 3),
                           "prop_buenos_predicha_prueba": round(REF["prop_buenos_predicha_prueba"], 4)}}
    if log.empty:
        return jsonify({"n_predicciones": 0, "alertas": [], **base})
    alertas, deriva = [], []
    for v in VARIABLES:
        actual = 100 * log[COL_BD[v]].isna().mean()
        ref = REF["faltantes_pct"][v]
        deriva.append({"variable": v, "faltantes_ref_pct": ref, "faltantes_uso_pct": round(actual, 1)})
        if len(log) >= MIN_REGISTROS_ALERTA and abs(actual - ref) > UMBRAL_DERIVA_PP:
            alertas.append(f"Deriva en {v}: {actual:.0f} % de faltantes en uso vs {ref:.0f} % en entrenamiento")
    prop = float((log["clase"] == "Héroe").mean())
    if len(log) >= MIN_REGISTROS_ALERTA and abs(prop - REF["prop_buenos_predicha_prueba"]) > 0.20:
        alertas.append("La proporción de héroes predichos se alejó más de 20 puntos de la observada en prueba")
    fb = pd.read_sql_query("SELECT r.id, r.real, p.clase FROM retroalimentacion r JOIN predicciones p USING(id)", c)
    exac = round(float((fb["real"] == fb["clase"]).mean()), 4) if len(fb) else None
    if exac is not None and len(fb) >= MIN_REGISTROS_ALERTA and exac < base["metricas_prueba"]["Exactitud"] - 0.10:
        alertas.append("La exactitud en uso cayó más de 10 puntos respecto de la prueba: revisar o reentrenar")
    log["dia"] = log["fecha"].str[:10]
    por_dia = log.groupby("dia").size().tail(14)
    zonas = log["zona"].value_counts().to_dict()
    return jsonify({
        "n_predicciones": int(len(log)), "prop_heroe_predicha": round(prop, 4),
        "latencia_media_ms": round(float(log["latencia_ms"].mean()), 1),
        "latencia_p95_ms": round(float(log["latencia_ms"].quantile(0.95)), 1),
        "por_dia": [{"dia": k, "n": int(v)} for k, v in por_dia.items()],
        "zonas": {z: int(zonas.get(z, 0)) for z in ["Héroe probable", "Zona incierta", "Villano probable"]},
        "deriva_faltantes": deriva,
        "mediana_log_apariciones_uso": round(float(np.log1p(log["appearances"]).median()), 3) if log["appearances"].notna().any() else None,
        "n_retroalimentacion": int(len(fb)), "exactitud_en_uso": exac,
        "ultimas": log.tail(10).iloc[::-1][["fecha", "clase", "zona", "prob_heroe", "latencia_ms"]].to_dict(orient="records"),
        "alertas": alertas, **base})


@app.errorhandler(413)
def demasiado_grande(_):
    return jsonify({"error": "Solicitud demasiado grande (máximo 16 KB)"}), 413


@app.errorhandler(429)
def demasiadas(_):
    return jsonify({"error": "Demasiadas solicitudes; intente en unos segundos"}), 429


# Solo en desarrollo local: servir también el front end desde Flask (en producción lo entrega nginx)
if os.environ.get("SERVIR_FRONTEND") == "1":
    from flask import send_from_directory
    FRONT = RAIZ / "frontend"

    @app.get("/")
    @app.get("/<path:archivo>")
    def front(archivo="index.html"):
        return send_from_directory(FRONT, archivo)


if __name__ == "__main__":   # solo para desarrollo; en producción se usa Gunicorn (ver despliegue/)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
