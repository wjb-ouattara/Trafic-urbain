const $ = id => document.getElementById(id);
const {DeckGL, PathLayer, SolidPolygonLayer, ScatterplotLayer, LightingEffect, AmbientLight, DirectionalLight} = deck;

// longueur, largeur, hauteur en mètres
const GABARITS = {voiture: [4.6, 1.9, 1.5], utilitaire: [6, 2.1, 2.5], moto: [2.2, .9, 1.4], camion: [8, 2.5, 3.4], accident: [5, 2, 1.7]};
let ville, avant, apres, recu = 0, intervalle = 100, mode = "accident", ws, zoom = 15;

// rouge (bloqué) → orange → vert (fluide) ; gris si personne ne roule
function couleur(f, alpha = 255) {
  if (f < 0) return [74, 88, 101, alpha];
  const a = [229, 72, 77], b = [245, 165, 36], c = [63, 185, 132];
  const [p, q, t] = f < .5 ? [a, b, f * 2] : [b, c, f * 2 - 1];
  return [...p.map((v, i) => Math.round(v + (q[i] - v) * t)), alpha];
}

const lumiere = new LightingEffect({
  ambiante: new AmbientLight({color: [255, 255, 255], intensity: 1.4}),
  soleil: new DirectionalLight({color: [255, 244, 225], intensity: 1.6, direction: [-1, 2, -3]}),
});

function empreinte(v) {
  let [L, l] = GABARITS[v.type] || GABARITS.voiture;
  const g = Math.max(1, 2 ** (16.6 - zoom));      // vus de loin, les véhicules sont grossis pour rester lisibles
  L *= g; l *= g;
  const a = v.angle * Math.PI / 180, s = Math.sin(a), c = Math.cos(a);
  const mx = 1 / (111320 * Math.cos(v.lat * Math.PI / 180)), my = 1 / 110574;
  // la position SUMO est celle du pare-chocs AVANT
  return [[0, l / 2], [0, -l / 2], [-L, -l / 2], [-L, l / 2]]
    .map(([x, y]) => [v.lon + (x * s + y * c) * mx, v.lat + (x * c - y * s) * my]);
}

function interpoler() {
  const k = Math.min(1, (performance.now() - recu) / intervalle);
  return apres.voitures.map(([id, lon, lat, angle, vit, type]) => {
    const p = avant?.index.get(id);
    if (p && Math.abs(p[1] - lon) < .004 && Math.abs(p[2] - lat) < .004) {
      const d = ((angle - p[3] + 540) % 360) - 180;
      return {id, type, vit, lon: p[1] + (lon - p[1]) * k, lat: p[2] + (lat - p[2]) * k, angle: p[3] + d * k};
    }
    return {id, type, vit, lon, lat, angle};
  });
}

let fond, carte;
const creerCarte = vue => new DeckGL({
  container: "carte", initialViewState: vue, controller: true, effects: [lumiere], layers: [],
  getTooltip: ({object: o, layer}) => {
    if (!o) return null;
    let texte;
    if (layer.id === "rues") texte = `${o.nom || "Rue sans nom"}\nLimite ${o.limite} km/h`;
    if (layer.id === "capteurs") {
      const m = apres?.capteurs[o.rue], hs = apres?.en_panne.includes(o.rue);
      texte = hs ? "Capteur en panne" : m ? `Capteur, mesure de ${heure(m[2])}\n${m[1]} véhicules/min\n${m[0] == null ? "vitesse inconnue" : m[0] + " km/h"}` : "Capteur : aucune mesure encore";
    }
    if (layer.id === "vehicules") texte = o.type === "accident" ? "Véhicule accidenté" : `${o.type}\n${o.vit} km/h`;
    return texte && {text: texte, style: {background: "#19212a", color: "#eef2f5", borderRadius: "6px", font: "13px system-ui"}};
  },
  onViewStateChange: ({viewState}) => { zoom = viewState.zoom; },
  onClick: ({coordinate, object, layer}) => {
    if (!coordinate) return;
    if (mode === "accident") envoyer({action: "accident", lon: coordinate[0], lat: coordinate[1], toutes_voies: $("toutes").checked});
    else if (layer?.id === "capteurs") envoyer({action: "capteur", rue: object.rue});
    else dire("Clique sur un capteur (point bleu)");
  },
});

function dessiner() {
  requestAnimationFrame(dessiner);
  if (!ville || !apres) return;
  const battement = .5 + .5 * Math.sin(performance.now() / 250);
  carte.setProps({layers: [
    ...fond,
    new PathLayer({id: "rues", data: ville.rues, getPath: r => r.chemin, getWidth: r => r.voies * 3.2, widthMinPixels: 1.5,
      getColor: (r, {index}) => couleur(apres.fluidite[index], 210), updateTriggers: {getColor: apres.t},
      capRounded: true, jointRounded: true, pickable: true, parameters: {depthWriteEnabled: false}}),
    new ScatterplotLayer({id: "capteurs", data: ville.capteurs, getPosition: c => c.p, getRadius: 4, radiusMinPixels: 3, radiusMaxPixels: 9,
      getFillColor: c => apres.en_panne.includes(c.rue) ? [20, 24, 30] : [94, 179, 255], stroked: true, getLineColor: [225, 240, 255], lineWidthMinPixels: 1,
      updateTriggers: {getFillColor: apres.en_panne.join()}, pickable: true, parameters: {depthWriteEnabled: false}}),
    new ScatterplotLayer({id: "feux", data: apres.feux, getPosition: f => [f[0], f[1], 1], getRadius: 1.6, radiusMinPixels: 2, radiusMaxPixels: 6,
      getFillColor: f => "Gg".includes(f[2]) ? [70, 220, 130] : "yYu".includes(f[2]) ? [255, 200, 60] : [240, 70, 70]}),
    new SolidPolygonLayer({id: "vehicules", data: interpoler(), extruded: true, getPolygon: empreinte,
      getElevation: v => (GABARITS[v.type] || GABARITS.voiture)[2] * Math.max(1, 2 ** (16.6 - zoom)),
      getFillColor: v => v.type === "accident" ? [255, 40, 60] : couleurVehicule(v.vit), pickable: true}),
    new ScatterplotLayer({id: "accidents", data: apres.accidents, getPosition: a => [a.lon, a.lat, 2], stroked: true, filled: false,
      getLineColor: a => a.debut == null ? [255, 194, 71] : [255, 60, 80], getRadius: 14 + 14 * battement, radiusMinPixels: 12 + 10 * battement,
      lineWidthMinPixels: 3, updateTriggers: {getRadius: battement}}),
  ]});
}
const couleurVehicule = v => couleur(Math.min(1, v / 45)).map((c, i) => i < 3 ? Math.min(255, c + 45) : c);

const heure = t => [t / 3600, t / 60 % 60, t % 60].map(x => String(Math.floor(x)).padStart(2, "0")).join(":");
const fr = n => n.toLocaleString("fr-FR");
let minuterie;
function dire(texte) {
  $("message").textContent = texte; $("message").classList.add("vu");
  clearTimeout(minuterie); minuterie = setTimeout(() => $("message").classList.remove("vu"), 3500);
}
const envoyer = m => ws?.readyState === 1 ? ws.send(JSON.stringify(m)) : dire("Simulation déconnectée");

function afficher(m) {
  $("horloge").textContent = heure(m.t);
  const attente = m.accidents.filter(a => a.debut == null).length;
  $("etat").textContent = m.pause ? "En pause" : `Temps simulé, vitesse réelle ×${fr(m.reelle)}` + (attente ? ". Accident en attente de place" : "");
  for (const k of ["vehicules", "arretes", "observations", "teleports"]) $("s-" + k).textContent = fr(m.stats[k]);
  $("s-vitesse").textContent = fr(m.stats.vitesse) + " km/h";
  $("pause").textContent = m.pause ? "Reprendre" : "Pause";
  document.querySelectorAll("#vitesses button").forEach(b => b.setAttribute("aria-pressed", +b.dataset.v === m.vitesse));
  if (document.activeElement !== $("demande")) { $("demande").value = m.stats.demande; texteDemande(); }
}
const texteDemande = () => $("d-texte").textContent = "×" + (+$("demande").value).toLocaleString("fr-FR", {minimumFractionDigits: 1});

function connecter() {
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.type === "message") return dire(m.texte);
    const t = performance.now();
    if (apres) intervalle = Math.min(1000, Math.max(60, .7 * intervalle + .3 * (t - recu)));
    m.index = new Map(m.voitures.map(v => [v[0], v]));
    avant = apres && m.t >= apres.t ? apres : null;
    apres = m; recu = t;
    afficher(m);
  };
  ws.onclose = () => { $("etat").textContent = "Déconnecté, nouvelle tentative…"; setTimeout(connecter, 2000); };
}

$("vitesses").onclick = e => e.target.dataset.v && envoyer({action: "vitesse", valeur: +e.target.dataset.v});
$("modes").onclick = e => {
  if (!e.target.dataset.m) return;
  mode = e.target.dataset.m;
  document.querySelectorAll("#modes button").forEach(b => b.setAttribute("aria-pressed", b.dataset.m === mode));
};
$("pause").onclick = () => envoyer({action: "pause"});
$("relancer").onclick = () => envoyer({action: "relancer"});
$("degager").onclick = () => envoyer({action: "degager"});
$("demande").oninput = texteDemande;
$("demande").onchange = e => { envoyer({action: "demande", facteur: +e.target.value}); e.target.blur(); };

fetch("api/carte").then(r => r.json()).then(v => {
  ville = v;
  const pts = v.rues.flatMap(r => r.chemin), xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const min = a => a.reduce((x, y) => Math.min(x, y)), max = a => a.reduce((x, y) => Math.max(x, y));
  const largeur = (max(xs) - min(xs)) * 111320 * Math.cos(ys[0] * Math.PI / 180);
  zoom = Math.log2(innerWidth * 156543 * Math.cos(ys[0] * Math.PI / 180) / largeur) - .3;
  carte = creerCarte({longitude: (min(xs) + max(xs)) / 2, latitude: (min(ys) + max(ys)) / 2, zoom, pitch: 50, bearing: -15, maxPitch: 75});
  fond = [
    new SolidPolygonLayer({id: "carrefours", data: v.carrefours, getPolygon: c => c, getFillColor: [58, 70, 82], parameters: {depthWriteEnabled: false}}),
    v.batiments.length && new SolidPolygonLayer({id: "batiments", data: v.batiments, getPolygon: b => b.p, getElevation: b => b.h, extruded: true,
    getFillColor: [62, 76, 91], material: {ambient: .5, diffuse: .6, shininess: 8}})];
  connecter(); dessiner();
}).catch(() => { $("etat").textContent = "Le serveur de simulation ne répond pas"; });
