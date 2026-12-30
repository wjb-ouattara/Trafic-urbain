import {AmbientLight, Deck, DirectionalLight, LightingEffect, MapView} from "@deck.gl/core";
import {PathLayer, ScatterplotLayer, SolidPolygonLayer} from "@deck.gl/layers";
import {formatClock} from "./format.js";
import {flowColor, interpolateVehicles, junctionView, overview, sizeOf, vehicleColor, vehicleFootprint} from "./geometry.js";
import {MAP_COLORS} from "./theme.js";

const VEHICLE_LABELS = {car: "Voiture", van: "Utilitaire", motorcycle: "Moto", truck: "Camion", accident: "Véhicule accidenté"};
const FLAT = {depthWriteEnabled: false};        // things lying on the ground do not hide each other
const TOOLTIP_STYLE = {borderRadius: "6px", font: "13px system-ui"};

/**
 * The 3D map. It draws by itself at each screen refresh, outside React: vehicles move 60 times per second or more,
 * while React only updates the panels when a frame arrives.
 */
export class CityMap {
  constructor(container, city, theme, onClick) {
    this.city = city;
    this.frame = this.previousVehicles = null;
    this.receivedAt = 0;
    this.interval = 100;                        // measured time between two frames, in ms
    this.views = {city: overview(city.roads, container.clientWidth), junction: junctionView(city.junctions)};
    const view = this.views.junction ?? this.views.city;
    this.zoom = view.zoom;
    this.deck = new Deck({
      parent: container, views: new MapView({id: "map", controller: true}), initialViewState: view, layers: [],
      deviceProps: {type: "webgl"},             // same drawing everywhere: WebGPU is still missing on some computers
      getTooltip: info => {
        const text = info.object && this.describe(info.object, info.layer.id);
        return text ? {text, style: {...TOOLTIP_STYLE, ...this.colors.tooltip}} : null;
      },
      onViewStateChange: ({viewState}) => { this.zoom = viewState.zoom; },
      onClick: info => {
        if (info.coordinate) onClick({lon: info.coordinate[0], lat: info.coordinate[1], sensor: info.layer?.id === "sensors" ? info.object.road : null});
      },
    });
    this.setTheme(theme);
    const loop = () => { this.request = requestAnimationFrame(loop); this.draw(); };
    loop();
  }

  setTheme(theme) {
    const {city} = this, colors = this.colors = MAP_COLORS[theme];
    this.theme = theme;
    this.staticLayers = [
      new SolidPolygonLayer({id: "junctions", data: city.junctions, getPolygon: j => j, getFillColor: colors.junction, parameters: FLAT}),
      new SolidPolygonLayer({id: "buildings", data: city.buildings, getPolygon: b => b.footprint, getElevation: b => b.height,
        extruded: true, getFillColor: colors.building, material: {ambient: .5, diffuse: .6, shininess: 8}}),
    ];
    this.deck.setProps({effects: [new LightingEffect({
      ambient: new AmbientLight({color: [255, 255, 255], intensity: colors.ambient}),
      sun: new DirectionalLight({color: [255, 244, 225], intensity: 1.6, direction: [-1, 2, -3]}),
    })]});
  }

  /** Pixels hidden by a panel at the bottom: the centre of the view moves up accordingly. */
  setHiddenBottom(pixels) {
    this.deck.setProps({views: new MapView({id: "map", controller: true, padding: {bottom: pixels}})});
  }

  /** name: "city" or "junction". */
  show(name) {
    // a new object each time, otherwise deck.gl ignores a second request for the same view
    this.deck.setProps({initialViewState: {...this.views[name], transitionDuration: 900}});
  }

  setFrame(frame) {
    const now = performance.now(), continues = this.frame && frame.t >= this.frame.t;       // false after a restart
    if (continues) this.interval = Math.min(1000, Math.max(60, .7 * this.interval + .3 * (now - this.receivedAt)));
    this.previousVehicles = continues ? this.index : null;
    this.index = new Map(frame.vehicles.map(v => [v[0], v]));
    this.frame = frame;
    this.receivedAt = now;
  }

  describe(object, layer) {
    if (layer === "roads") return `${object.name || "Rue sans nom"}\nLimite ${object.speed_limit_kmh} km/h`;
    if (layer === "vehicles") return VEHICLE_LABELS[object.type] + (object.type === "accident" ? "" : `\n${object.speed} km/h`);
    if (layer !== "sensors" || !this.frame) return null;
    if (this.frame.failed_sensors.includes(object.road)) return "Capteur en panne";
    const measure = this.frame.sensors[object.road];
    if (!measure) return "Capteur, aucune mesure reçue";
    const [speed, vehicles, measuredAt] = measure;
    return `Capteur, mesure de ${formatClock(measuredAt + this.frame.clock - this.frame.t)}\n${vehicles} véhicules/min\n`
      + (speed == null ? "vitesse inconnue" : `${speed} km/h`);
  }

  draw() {
    const {frame, city, colors} = this;
    if (!frame) return;
    const now = performance.now(), pulse = .5 + .5 * Math.sin(now / 250);
    const scale = Math.max(1, 2 ** (16.6 - this.zoom));         // enlarged from far away, to stay readable
    const vehicles = interpolateVehicles(frame.vehicles, this.previousVehicles, Math.min(1, (now - this.receivedAt) / this.interval));
    this.deck.setProps({layers: [
      ...this.staticLayers,
      new PathLayer({id: "roads", data: city.roads, getPath: r => r.path, getWidth: r => r.lanes * 3.2, widthMinPixels: 1.5,
        getColor: (r, {index}) => flowColor(frame.flow[index], 210, colors.emptyRoad), updateTriggers: {getColor: [frame.t, this.theme]},
        capRounded: true, jointRounded: true, pickable: true, parameters: FLAT}),
      new ScatterplotLayer({id: "sensors", data: city.sensors, getPosition: s => s.position, getRadius: 4, radiusMinPixels: 3, radiusMaxPixels: 9,
        getFillColor: s => frame.failed_sensors.includes(s.road) ? colors.failedSensor : colors.sensor,
        updateTriggers: {getFillColor: [frame.failed_sensors.join(), this.theme]},
        stroked: true, getLineColor: colors.sensorEdge, lineWidthMinPixels: 1, pickable: true, parameters: FLAT}),
      new ScatterplotLayer({id: "traffic-lights", data: frame.traffic_lights, getPosition: l => [l[0], l[1], 1], getRadius: 1.6, radiusMinPixels: 2, radiusMaxPixels: 6,
        getFillColor: l => "Gg".includes(l[2]) ? [70, 220, 130] : "yYu".includes(l[2]) ? [255, 200, 60] : [240, 70, 70]}),
      new SolidPolygonLayer({id: "vehicles", data: vehicles, extruded: true, getPolygon: v => vehicleFootprint(v, scale),
        getElevation: v => sizeOf(v.type)[2] * scale, getFillColor: v => v.type === "accident" ? [255, 40, 60] : vehicleColor(v.speed, colors.vehicleShift), pickable: true}),
      new ScatterplotLayer({id: "accidents", data: frame.accidents, getPosition: a => [a.lon, a.lat, 2], stroked: true, filled: false,
        getLineColor: a => a.started_at == null ? [255, 194, 71] : [255, 60, 80], getRadius: 14 + 14 * pulse, radiusMinPixels: 12 + 10 * pulse,
        lineWidthMinPixels: 3}),
    ]});
  }

  destroy() {
    cancelAnimationFrame(this.request);
    this.deck.finalize();
  }
}
