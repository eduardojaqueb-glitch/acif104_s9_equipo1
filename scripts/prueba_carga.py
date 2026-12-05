"""
Prueba de carga y de seguridad de la API (RNF3 y RNF4).

Uso (en el VPS, después de instalar):
    # 1) Capacidad: golpea Gunicorn directamente (sin el límite de nginx)
    python3 scripts/prueba_carga.py capacidad --url http://127.0.0.1:8000 --usuarios 20 --solicitudes 600
    # 2) Abuso: ráfaga desde una sola IP a través de nginx (debe responder 429)
    python3 scripts/prueba_carga.py abuso --url http://127.0.0.1 --solicitudes 100

Criterios de aceptación (definidos en el informe):
    RNF3: 20 usuarios concurrentes, >= 600 solicitudes, p95 < 1000 ms y 0 % de errores.
    RNF4: con > 10 solicitudes/s desde una IP, nginx responde 429; > 16 KB -> 413; valores inválidos -> 400.
Solo usa la biblioteca estándar de Python.
"""
import argparse
import json
import random
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def pedir(url, cuerpo=None, timeout=30):
    datos = None if cuerpo is None else json.dumps(cuerpo).encode()
    req = urllib.request.Request(url, data=datos, headers={"Content-Type": "application/json"},
                                 method="POST" if cuerpo is not None else "GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            codigo = r.status
    except urllib.error.HTTPError as e:
        codigo = e.code
    except Exception:  # noqa: BLE001  (timeout, conexión rechazada)
        codigo = 0
    return codigo, (time.perf_counter() - t0) * 1000


def perfil_aleatorio(op, rng):
    p = {c: rng.choice([""] + v) for c, v in op.items()}
    p["APPEARANCES"] = rng.choice(["", rng.randint(1, 500)])
    p["YEAR"] = rng.choice(["", rng.randint(1935, 2013)])
    return p


def percentil(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q / 100 * (len(xs) - 1))))]


def capacidad(url, usuarios, n):
    with urllib.request.urlopen(f"{url}/api/opciones") as r:
        op = json.loads(r.read())["opciones"]
    rng = random.Random(42)
    cuerpos = [perfil_aleatorio(op, rng) for _ in range(n)]
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=usuarios) as ex:
        res = list(ex.map(lambda c: pedir(f"{url}/api/predecir", c), cuerpos))
    dur = time.perf_counter() - t0
    lat = [l for c, l in res if c == 200]
    errores = sum(1 for c, _ in res if c != 200)
    out = {"prueba": "capacidad", "usuarios_concurrentes": usuarios, "solicitudes": n, "duracion_s": round(dur, 2),
           "rendimiento_sol_s": round(n / dur, 1), "errores": errores, "pct_errores": round(100 * errores / n, 2),
           "lat_media_ms": round(statistics.mean(lat), 1) if lat else None,
           "lat_p50_ms": round(percentil(lat, 50), 1) if lat else None,
           "lat_p95_ms": round(percentil(lat, 95), 1) if lat else None,
           "lat_p99_ms": round(percentil(lat, 99), 1) if lat else None}
    out["cumple_RNF3"] = bool(lat) and out["lat_p95_ms"] < 1000 and errores == 0
    return out


def abuso(url, n):
    with ThreadPoolExecutor(max_workers=25) as ex:
        res = list(ex.map(lambda _: pedir(f"{url}/api/predecir", {"SEX": "Male Characters"}), range(n)))
    codigos = {}
    for c, _ in res:
        codigos[str(c)] = codigos.get(str(c), 0) + 1
    grande = pedir(f"{url}/api/predecir", {"ID": "x" * 20000})[0]
    invalido = pedir(f"{url}/api/predecir", {"ID": "Identidad inventada", "YEAR": 3000})[0]
    out = {"prueba": "abuso", "rafaga_solicitudes": n, "codigos": codigos,
           "rechazadas_429": codigos.get("429", 0), "cuerpo_20KB": grande, "valores_invalidos": invalido}
    out["cumple_RNF4"] = out["rechazadas_429"] > 0 and grande == 413 and invalido == 400
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tipo", choices=["capacidad", "abuso"])
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--usuarios", type=int, default=20)
    ap.add_argument("--solicitudes", type=int, default=600)
    a = ap.parse_args()
    r = capacidad(a.url.rstrip("/"), a.usuarios, a.solicitudes) if a.tipo == "capacidad" else abuso(a.url.rstrip("/"), a.solicitudes)
    print(json.dumps(r, ensure_ascii=False, indent=2))
