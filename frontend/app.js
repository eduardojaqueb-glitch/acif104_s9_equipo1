// Front end de «¿Héroe o villano?»: consume la API REST en /api (misma máquina, vía nginx).
const API = "/api";
const ETIQ = {ID:"Tipo de identidad", SEX:"Sexo", EYE:"Color de ojos", HAIR:"Color de pelo", ALIVE:"Estado",
              APPEARANCES:"Apariciones", YEAR:"Año de debut"};
const TRAD = {"Secret Identity":"Identidad secreta","Public Identity":"Identidad pública","Identity Unknown":"Identidad desconocida",
  "Male Characters":"Masculino","Female Characters":"Femenino","Genderless Characters":"Sin género","Transgender Characters":"Transgénero",
  "Living Characters":"Vivo","Deceased Characters":"Fallecido"};
const COLORES = {Black:"negro",Blue:"azul",Brown:"café",Green:"verde",Red:"rojo",White:"blanco",Yellow:"amarillo",Grey:"gris",Gray:"gris",
  Hazel:"avellana",Purple:"morado",Violet:"violeta",Orange:"naranjo",Gold:"dorado",Pink:"rosado",Amber:"ámbar",Blond:"rubio",
  Silver:"plateado",Platinum:"platinado",Photocellular:"fotocelular",Magenta:"magenta",Auburn:"caoba",Strawberry:"rubio rojizo",
  Reddish:"castaño rojizo",Light:"claro",Brown2:"café"};
const ORDEN = ["ID","SEX","ALIVE","EYE","HAIR"];
const EJEMPLOS = {
  heroe:  {ID:"Public Identity", SEX:"Female Characters", ALIVE:"Living Characters", EYE:"Blue Eyes", HAIR:"Blond Hair", APPEARANCES:250, YEAR:1975},
  villano:{ID:"Secret Identity", SEX:"Male Characters", ALIVE:"Living Characters", EYE:"Red Eyes", HAIR:"", APPEARANCES:3, YEAR:2005},
  rompe:  {ID:"Public Identity", SEX:"Female Characters", ALIVE:"Living Characters", EYE:"Brown Eyes", HAIR:"Black Hair", APPEARANCES:13, YEAR:1988}
};
const FRASES = {"Strawberry Blond":"rubio rojizo","Platinum Blond":"rubio platinado","Reddish Brown":"castaño rojizo","Light Brown":"café claro"};
const t = v => {
  if (TRAD[v]) return TRAD[v];
  const f = v.replace(/ (Eyes|Hair)$/, "");
  if (FRASES[f]) return FRASES[f].charAt(0).toUpperCase() + FRASES[f].slice(1);
  if (v === "Bald") return "Calvo";
  const base = v.replace(/ (Eyes|Hair)$/, "");
  const s = base.split(" ").map(w => COLORES[w] || w.toLowerCase()).join(" ");
  return s.charAt(0).toUpperCase() + s.slice(1);
};
const dec = (x, d=1) => Number(x).toFixed(d).replace(".", ",");
const pct = x => dec(x*100, 1) + " %";
let ultimoId = null, info = null;

// ---------- navegación
function ir(tab){
  document.querySelectorAll("nav button").forEach(x => x.setAttribute("aria-selected", x.dataset.tab === tab));
  document.querySelectorAll(".vista").forEach(s => s.classList.toggle("oculto", s.id !== tab));
  if (tab === "monitoreo") cargarMonitoreo();
  window.scrollTo(0, 0);
}
document.querySelectorAll("nav button").forEach(b => b.addEventListener("click", () => ir(b.dataset.tab)));
document.querySelectorAll("[data-ir]").forEach(b => b.addEventListener("click", () => ir(b.dataset.ir)));

// ---------- carga inicial
async function iniciar(){
  info = await (await fetch(`${API}/opciones`)).json();
  const cont = document.getElementById("campos-cat");
  ORDEN.filter(v => info.opciones[v]).forEach(v => {
    const lab = document.createElement("label"); lab.textContent = ETIQ[v];
    const sel = document.createElement("select"); sel.name = v;
    sel.append(new Option("No informado", ""));
    info.opciones[v].map(o => [t(o), o]).sort((a, b) => a[0].localeCompare(b[0], "es")).forEach(([txt, o]) => sel.append(new Option(txt, o)));
    lab.append(sel); cont.append(lab);
  });
  const m = info.metricas_prueba;
  const k = [["Modelo", info.modelo], ["Exactitud (prueba)", pct(m.Exactitud)], ["F1 (prueba)", dec(m.F1, 3)],
             ["AUC (prueba)", dec(m["ROC-AUC"], 3)], ["Calibración", {platt:"Platt", isotonica:"Isotónica", ninguna:"Sin calibrar"}[info.calibracion]],
             ["Umbral de decisión", dec(info.umbral, 2)], ["Explicación", info.explicacion]];
  document.getElementById("metricas").innerHTML = k.map(([a, b]) => `<div class="kpi">${a}<b style="font-size:${String(b).length > 14 ? 15 : 22}px">${b}</b></div>`).join("");
}

// ---------- ejemplos
document.querySelectorAll("[data-ejemplo]").forEach(b => b.addEventListener("click", () => {
  const e = EJEMPLOS[b.dataset.ejemplo], f = document.getElementById("form");
  Object.entries(e).forEach(([k, v]) => { const el = f.elements[k]; if (el) el.value = v; });
  f.requestSubmit();
}));

// ---------- predicción
document.getElementById("form").addEventListener("submit", async ev => {
  ev.preventDefault();
  const datos = Object.fromEntries(new FormData(ev.target).entries());
  const err = document.getElementById("error"); err.classList.add("oculto");
  let r, d;
  try { r = await fetch(`${API}/predecir`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(datos)}); d = await r.json(); }
  catch { err.textContent = "No se pudo conectar con la API."; err.classList.remove("oculto"); return; }
  if (!r.ok){ err.textContent = (d.errores || [d.error || "Error al predecir"]).join(" · "); err.classList.remove("oculto"); return; }
  ultimoId = d.id; document.getElementById("gracias").textContent = "";
  document.getElementById("vacio").classList.add("oculto");
  document.getElementById("resultado").classList.remove("oculto");
  const p = d.prob_heroe, heroe = d.clase === "Héroe";
  document.getElementById("dona").style.background = `conic-gradient(#4f9dff 0 ${p*100}%, #ff7a3d ${p*100}% 100%)`;
  const tr = document.getElementById("tarjeta-resumen");
  tr.classList.remove("es-heroe", "es-villano"); void tr.offsetWidth;
  tr.classList.add(d.zona.startsWith("Héroe") ? "es-heroe" : d.zona.startsWith("Villano") ? "es-villano" : "es-incierta");
  document.getElementById("pct").textContent = pct(p);
  const z = document.getElementById("zona");
  z.textContent = d.zona; z.className = "zona " + (d.zona.startsWith("Héroe") ? "heroe" : d.zona.startsWith("Villano") ? "villano" : "incierta");
  const v = document.getElementById("veredicto");
  v.textContent = heroe ? "Probable héroe" : "Probable villano"; v.style.color = heroe ? "#9cc9ff" : "#ffb98a";
  document.getElementById("detalle").textContent =
    `Umbral de decisión ${dec(d.umbral, 2)} · ${d.zona === "Zona incierta" ? "los rasgos no alcanzan para decidir con confianza" : "zona de alta confianza"} · ${dec(d.latencia_ms, 0)} ms`;
  document.getElementById("metodo").textContent = d.metodo_explicacion;
  const ex = d.explicacion, max = Math.max(...ex.map(x => Math.abs(x.aporte)), 1e-6);
  const aH = ex.filter(x => x.aporte > 0)[0], aV = ex.filter(x => x.aporte < 0)[0];
  document.getElementById("frase").innerHTML =
    (aH ? `Lo que más empujó hacia <b class="t-heroe">héroe</b> fue <b>${ETIQ[aH.variable]}</b>` : "Ningún rasgo empujó hacia héroe") +
    (aV ? `; hacia <b class="t-villano">villano</b>, <b>${ETIQ[aV.variable]}</b>.` : ".");
  document.getElementById("barras").innerHTML = ex.map(x => {
    const w = Math.abs(x.aporte) / max * 50, pos = x.aporte >= 0;
    return `<div class="barra-var"><span>${ETIQ[x.variable]}</span>
      <div class="pista" role="img" aria-label="aporte ${dec(x.aporte, 3)}"><span style="${pos ? "left:50%" : `left:${50-w}%`};width:${w}%;background:${pos ? "linear-gradient(90deg,#4f9dff,#2563eb)" : "linear-gradient(90deg,#ea580c,#ffb347)"}"></span></div>
      <span class="suave">${x.aporte > 0 ? "+" : ""}${dec(x.aporte, 3)}</span></div>`;
  }).join("");
});

document.querySelectorAll("[data-real]").forEach(b => b.addEventListener("click", async () => {
  if (!ultimoId) return;
  const r = await fetch(`${API}/retroalimentacion`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({id:ultimoId, real:b.dataset.real})});
  document.getElementById("gracias").textContent = r.ok ? "Gracias: se usa para medir la exactitud en uso." : "No se pudo registrar.";
}));

// ---------- monitoreo (gráficos SVG simples, sin librerías)
function barrasSVG(datos, color){
  if (!datos.length) return `<p class="suave">Sin datos todavía.</p>`;
  const W = 520, H = 180, TOP = 24, max = Math.max(...datos.map(d => d.v), 1), paso = W / datos.length, bw = Math.min(paso * 0.7, 90);
  return `<svg viewBox="0 0 ${W} ${H + TOP + 30}" role="img" aria-label="gráfico de barras">` + datos.map((d, i) => {
    const h = d.v / max * H, x = i * paso + (paso - bw) / 2, y = TOP + H - h;
    return `<rect x="${x}" y="${y}" width="${bw}" height="${Math.max(h, 1)}" rx="8" fill="${d.c || color}"></rect>
      <text x="${x + bw/2}" y="${y - 6}" text-anchor="middle" font-size="13" font-weight="700" fill="#141b2d">${d.v}</text>
      <text x="${x + bw/2}" y="${TOP + H + 18}" text-anchor="middle" font-size="11" fill="#5b6678">${d.e}</text>`;
  }).join("") + `<line x1="0" x2="${W}" y1="${TOP + H}" y2="${TOP + H}" stroke="#dde3ec"></line></svg>`;
}
async function cargarMonitoreo(){
  const d = await (await fetch(`${API}/monitoreo`)).json();
  document.getElementById("alertas").innerHTML = (d.alertas && d.alertas.length)
    ? d.alertas.map(a => `<p class="alerta">${a}</p>`).join("") : `<p class="ok">Sin alertas: el uso se mantiene dentro de los rangos del entrenamiento.</p>`;
  const k = [["Predicciones", d.n_predicciones || 0]];
  if (d.n_predicciones){
    k.push(["% héroes predichos", pct(d.prop_heroe_predicha)], ["Latencia media", dec(d.latencia_media_ms, 0) + " ms"],
           ["Latencia p95", dec(d.latencia_p95_ms, 0) + " ms"], ["Retroalimentaciones", d.n_retroalimentacion],
           ["Exactitud en uso", d.exactitud_en_uso == null ? "—" : pct(d.exactitud_en_uso)], ["Exactitud en prueba", pct(d.metricas_prueba.Exactitud)]);
  }
  document.getElementById("kpis").innerHTML = k.map(([a, b]) => `<div class="kpi">${a}<b>${b}</b></div>`).join("");
  document.getElementById("grafico-dias").innerHTML = barrasSVG((d.por_dia || []).map(x => ({e: x.dia.slice(5), v: x.n})), "#4f9dff");
  const zc = {"Héroe probable":"#2563eb", "Zona incierta":"#a3adc2", "Villano probable":"#ea580c"};
  document.getElementById("grafico-zonas").innerHTML = barrasSVG(Object.entries(d.zonas || {}).map(([e, v]) => ({e, v, c: zc[e]})));
  document.getElementById("deriva").innerHTML = (d.deriva_faltantes || []).map(x =>
    `<tr><td>${ETIQ[x.variable] || x.variable}</td><td>${dec(x.faltantes_ref_pct)} %</td><td>${dec(x.faltantes_uso_pct)} %</td></tr>`).join("");
  document.getElementById("ultimas").innerHTML = (d.ultimas || []).map(x =>
    `<tr><td>${String(x.fecha).replace("T", " ").replace("+00:00", "")}</td><td>${x.clase}</td><td>${x.zona}</td><td>${pct(x.prob_heroe)}</td><td>${dec(x.latencia_ms, 0)} ms</td></tr>`).join("");
}
document.getElementById("refrescar").addEventListener("click", cargarMonitoreo);
iniciar();
