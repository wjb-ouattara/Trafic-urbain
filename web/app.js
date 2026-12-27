const $ = id => document.getElementById(id);
const {DeckGL, PathLayer, SolidPolygonLayer, ScatterplotLayer, LightingEffect, AmbientLight, DirectionalLight} = deck;

// length, width, height in metres
const VEHICLE_SIZES = {car: [4.6, 1.9, 1.5], van: [6, 2.1, 2.5], motorcycle: [2.2, .9, 1.4], truck: [8, 2.5, 3.4], accident: [5, 2, 1.7]};
const VEHICLE_LABELS = {car: "Voiture", van: "Utilitaire", motorcycle: "Moto", truck: "Camion", accident: "Véhicule accidenté"};
let city, previousFrame, currentFrame, receivedAt = 0, frameInterval = 100, clickMode = "accident", socket, zoom = 15;

// red (blocked) → orange → green (free flow); grey when the road is empty
function flowColor(flow, alpha = 255) {
  if (flow < 0) return [74, 88, 101, alpha];
  const red = [229, 72, 77], orange = [245, 165, 36], green = [63, 185, 132];
  const [from, to, t] = flow < .5 ? [red, orange, flow * 2] : [orange, green, flow * 2 - 1];
  return [...from.map((v, i) => Math.round(v + (to[i] - v) * t)), alpha];
}
const vehicleColor = speed => flowColor(Math.min(1, speed / 45)).map((c, i) => i < 3 ? Math.min(255, c + 45) : c);

const lighting = new LightingEffect({
  ambient: new AmbientLight({color: [255, 255, 255], intensity: 1.4}),
  sun: new DirectionalLight({color: [255, 244, 225], intensity: 1.6, direction: [-1, 2, -3]}),
});

// vehicles are enlarged when seen from far away, to stay readable
const vehicleScale = () => Math.max(1, 2 ** (16.6 - zoom));

function vehicleFootprint(vehicle) {
  let [length, width] = VEHICLE_SIZES[vehicle.type] || VEHICLE_SIZES.car;
  length *= vehicleScale(); width *= vehicleScale();
  const angle = vehicle.angle * Math.PI / 180, s = Math.sin(angle), c = Math.cos(angle);
  const lonPerMetre = 1 / (111320 * Math.cos(vehicle.lat * Math.PI / 180)), latPerMetre = 1 / 110574;
  // the SUMO position is the FRONT bumper
  return [[0, width / 2], [0, -width / 2], [-length, -width / 2], [-length, width / 2]]
    .map(([x, y]) => [vehicle.lon + (x * s + y * c) * lonPerMetre, vehicle.lat + (x * c - y * s) * latPerMetre]);
}

function interpolateVehicles() {
  const k = Math.min(1, (performance.now() - receivedAt) / frameInterval);
  return currentFrame.vehicles.map(([id, lon, lat, angle, speed, type]) => {
    const p = previousFrame?.vehicleIndex.get(id);
    if (p && Math.abs(p[1] - lon) < .004 && Math.abs(p[2] - lat) < .004) {
      const turn = ((angle - p[3] + 540) % 360) - 180;
      return {id, type, speed, lon: p[1] + (lon - p[1]) * k, lat: p[2] + (lat - p[2]) * k, angle: p[3] + turn * k};
    }
    return {id, type, speed, lon, lat, angle};
  });
}

let staticLayers, map;
const createMap = initialViewState => new DeckGL({
  container: "map", initialViewState, controller: true, effects: [lighting], layers: [],
  getTooltip: ({object: o, layer}) => {
    if (!o) return null;
    let text;
    if (layer.id === "roads") text = `${o.name || "Rue sans nom"}\nLimite ${o.speed_limit_kmh} km/h`;
    if (layer.id === "sensors") {
      const measure = currentFrame?.sensors[o.road], failed = currentFrame?.failed_sensors.includes(o.road);
      text = failed ? "Capteur en panne" : measure ? `Capteur, mesure de ${formatTime(measure[2] + currentFrame.clock - currentFrame.t)}\n${measure[1]} véhicules/min\n${measure[0] == null ? "vitesse inconnue" : measure[0] + " km/h"}` : "Capteur : aucune mesure encore";
    }
    if (layer.id === "vehicles") text = VEHICLE_LABELS[o.type] + (o.type === "accident" ? "" : `\n${o.speed} km/h`);
    return text && {text, style: {background: "#19212a", color: "#eef2f5", borderRadius: "6px", font: "13px system-ui"}};
  },
  onViewStateChange: ({viewState}) => { zoom = viewState.zoom; },
  onClick: ({coordinate, object, layer}) => {
    if (!coordinate) return;
    if (clickMode === "accident") send({action: "create_accident", lon: coordinate[0], lat: coordinate[1], all_lanes: $("all-lanes").checked});
    else if (layer?.id === "sensors") send({action: "set_sensor_failure", road: object.road, failed: !currentFrame.failed_sensors.includes(object.road)});
    else showMessage("Clique sur un capteur (point bleu)");
  },
});

function draw() {
  requestAnimationFrame(draw);
  if (!city || !currentFrame) return;
  const pulse = .5 + .5 * Math.sin(performance.now() / 250);
  map.setProps({layers: [
    ...staticLayers,
    new PathLayer({id: "roads", data: city.roads, getPath: r => r.path, getWidth: r => r.lanes * 3.2, widthMinPixels: 1.5,
      getColor: (r, {index}) => flowColor(currentFrame.flow[index], 210), updateTriggers: {getColor: currentFrame.t},
      capRounded: true, jointRounded: true, pickable: true, parameters: {depthWriteEnabled: false}}),
    new ScatterplotLayer({id: "sensors", data: city.sensors, getPosition: s => s.position, getRadius: 4, radiusMinPixels: 3, radiusMaxPixels: 9,
      getFillColor: s => currentFrame.failed_sensors.includes(s.road) ? [20, 24, 30] : [94, 179, 255], stroked: true, getLineColor: [225, 240, 255], lineWidthMinPixels: 1,
      updateTriggers: {getFillColor: currentFrame.failed_sensors.join()}, pickable: true, parameters: {depthWriteEnabled: false}}),
    new ScatterplotLayer({id: "traffic-lights", data: currentFrame.traffic_lights, getPosition: l => [l[0], l[1], 1], getRadius: 1.6, radiusMinPixels: 2, radiusMaxPixels: 6,
      getFillColor: l => "Gg".includes(l[2]) ? [70, 220, 130] : "yYu".includes(l[2]) ? [255, 200, 60] : [240, 70, 70]}),
    new SolidPolygonLayer({id: "vehicles", data: interpolateVehicles(), extruded: true, getPolygon: vehicleFootprint,
      getElevation: v => (VEHICLE_SIZES[v.type] || VEHICLE_SIZES.car)[2] * vehicleScale(),
      getFillColor: v => v.type === "accident" ? [255, 40, 60] : vehicleColor(v.speed), pickable: true}),
    new ScatterplotLayer({id: "accidents", data: currentFrame.accidents, getPosition: a => [a.lon, a.lat, 2], stroked: true, filled: false,
      getLineColor: a => a.started_at == null ? [255, 194, 71] : [255, 60, 80], getRadius: 14 + 14 * pulse, radiusMinPixels: 12 + 10 * pulse,
      lineWidthMinPixels: 3, updateTriggers: {getRadius: pulse}}),
  ]});
}

const formatTime = t => [t / 3600 % 24, t / 60 % 60, t % 60].map(x => String(Math.floor(x)).padStart(2, "0")).join(":");
const formatNumber = n => n.toLocaleString("fr-FR");
let messageTimer;
function showMessage(text) {
  $("message").textContent = text; $("message").classList.add("visible");
  clearTimeout(messageTimer); messageTimer = setTimeout(() => $("message").classList.remove("visible"), 3500);
}
const send = command => socket?.readyState === 1 ? socket.send(JSON.stringify(command)) : showMessage("Simulation déconnectée");

function updatePanel(frame) {
  $("clock").textContent = formatTime(frame.clock);
  $("scenario").textContent = frame.scenario ?? "Simulation libre";
  const pending = frame.accidents.some(a => a.started_at == null);
  $("status").textContent = frame.finished ? "Scénario terminé" : frame.paused ? "En pause" : `Temps simulé, vitesse réelle ×${formatNumber(frame.actual_speed)}` + (pending ? ". Accident en attente de place" : "");
  for (const key of ["vehicles", "stopped", "observations", "teleports"]) $("stat-" + key).textContent = formatNumber(frame.stats[key]);
  $("stat-mean-speed").textContent = formatNumber(frame.stats.mean_speed_kmh) + " km/h";
  $("pause").textContent = frame.paused ? "Reprendre" : "Pause";
  document.querySelectorAll("#speeds button").forEach(b => b.setAttribute("aria-pressed", +b.dataset.speed === frame.speed));
  if (document.activeElement !== $("demand")) { $("demand").value = frame.stats.demand_factor; updateDemandLabel(); }
}
const updateDemandLabel = () => $("demand-label").textContent = "×" + (+$("demand").value).toLocaleString("fr-FR", {minimumFractionDigits: 1});

function connect() {
  socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws?client=web`);
  socket.onmessage = e => {
    const message = JSON.parse(e.data);
    if (message.type === "message") return showMessage(message.text);
    const now = performance.now();
    if (currentFrame) frameInterval = Math.min(1000, Math.max(60, .7 * frameInterval + .3 * (now - receivedAt)));
    message.vehicleIndex = new Map(message.vehicles.map(v => [v[0], v]));
    previousFrame = currentFrame && message.t >= currentFrame.t ? currentFrame : null;
    currentFrame = message; receivedAt = now;
    updatePanel(message);
  };
  socket.onclose = () => { $("status").textContent = "Déconnecté, nouvelle tentative…"; setTimeout(connect, 2000); };
}

$("speeds").onclick = e => e.target.dataset.speed && send({action: "set_speed", value: +e.target.dataset.speed});
$("click-modes").onclick = e => {
  if (!e.target.dataset.mode) return;
  clickMode = e.target.dataset.mode;
  document.querySelectorAll("#click-modes button").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === clickMode));
};
$("pause").onclick = () => send({action: "set_paused", paused: !currentFrame?.paused});
$("restart").onclick = () => send({action: "restart"});
$("clear-accidents").onclick = () => send({action: "clear_accidents"});
$("demand").oninput = updateDemandLabel;
$("demand").onchange = e => { send({action: "set_demand", factor: +e.target.value}); e.target.blur(); };

fetch("api/map").then(r => r.json()).then(data => {
  city = data;
  const points = data.roads.flatMap(r => r.path), lons = points.map(p => p[0]), lats = points.map(p => p[1]);
  const min = a => a.reduce((x, y) => Math.min(x, y)), max = a => a.reduce((x, y) => Math.max(x, y));
  const cityWidth = (max(lons) - min(lons)) * 111320 * Math.cos(lats[0] * Math.PI / 180);
  zoom = Math.log2(innerWidth * 156543 * Math.cos(lats[0] * Math.PI / 180) / cityWidth) - .3;
  map = createMap({longitude: (min(lons) + max(lons)) / 2, latitude: (min(lats) + max(lats)) / 2, zoom, pitch: 50, bearing: -15, maxPitch: 75});
  staticLayers = [
    new SolidPolygonLayer({id: "junctions", data: data.junctions, getPolygon: j => j, getFillColor: [58, 70, 82], parameters: {depthWriteEnabled: false}}),
    data.buildings.length && new SolidPolygonLayer({id: "buildings", data: data.buildings, getPolygon: b => b.footprint, getElevation: b => b.height, extruded: true,
      getFillColor: [62, 76, 91], material: {ambient: .5, diffuse: .6, shininess: 8}})];
  connect(); draw();
}).catch(() => { $("status").textContent = "Le serveur de simulation ne répond pas"; });
