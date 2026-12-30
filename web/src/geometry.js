/** Shapes and colours of the map. No drawing here, so that it can be tested alone. */

// length, width, height in metres
export const VEHICLE_SIZES = {car: [4.6, 1.9, 1.5], van: [6, 2.1, 2.5], motorcycle: [2.2, .9, 1.4], truck: [8, 2.5, 3.4], accident: [5, 2, 1.7]};
export const sizeOf = type => VEHICLE_SIZES[type] || VEHICLE_SIZES.car;

const RED = [229, 72, 77], ORANGE = [245, 165, 36], GREEN = [63, 185, 132];

/** Red (blocked), orange, green (free flow); grey when the road is empty. */
export function flowColor(flow, alpha = 255, empty = [74, 88, 101]) {
  if (flow < 0) return [...empty, alpha];
  const [from, to, t] = flow < .5 ? [RED, ORANGE, flow * 2] : [ORANGE, GREEN, flow * 2 - 1];
  return [...from.map((v, i) => Math.round(v + (to[i] - v) * t)), alpha];
}

/** shift makes vehicles lighter or darker than the road, depending on the theme. */
export const vehicleColor = (speed, shift) =>
  flowColor(Math.min(1, speed / 45)).map((c, i) => i < 3 ? Math.max(0, Math.min(255, c + shift)) : c);

/** Corners on the ground. The SUMO position is the FRONT bumper; angles are clockwise from the north. */
export function vehicleFootprint(vehicle, scale = 1) {
  const [length, width] = sizeOf(vehicle.type).map(x => x * scale);
  const angle = vehicle.angle * Math.PI / 180, s = Math.sin(angle), c = Math.cos(angle);
  const lonPerMetre = 1 / (111320 * Math.cos(vehicle.lat * Math.PI / 180)), latPerMetre = 1 / 110574;
  return [[0, width / 2], [0, -width / 2], [-length, -width / 2], [-length, width / 2]]
    .map(([x, y]) => [vehicle.lon + (x * s + y * c) * lonPerMetre, vehicle.lat + (x * c - y * s) * latPerMetre]);
}

/** Vehicles between two frames; progress goes from 0 (previous) to 1 (current). previous: map of id to vehicle. */
export function interpolateVehicles(vehicles, previous, progress) {
  return vehicles.map(([id, lon, lat, angle, speed, type]) => {
    const p = previous?.get(id);
    // SUMO sometimes moves a blocked vehicle far away: jump instead of sliding through the city
    if (!p || Math.abs(p[1] - lon) >= .004 || Math.abs(p[2] - lat) >= .004) return {id, type, speed, lon, lat, angle};
    const turn = ((angle - p[3] + 540) % 360) - 180;
    return {id, type, speed, lon: p[1] + (lon - p[1]) * progress, lat: p[2] + (lat - p[2]) * progress, angle: p[3] + turn * progress};
  });
}

// Boulevard Mohamed Zerktouni x Boulevard Brahim Roudani: the junction shown in detail by the 3D view
const JUNCTION = {longitude: -7.629656, latitude: 33.585537};

/** Close view of the main junction, or null in a city that does not have it. */
export function junctionView(junctions) {
  const near = ([lon, lat]) => Math.abs(lon - JUNCTION.longitude) < 6e-4 && Math.abs(lat - JUNCTION.latitude) < 6e-4;
  return junctions.some(outline => near(outline[0])) ? {...JUNCTION, zoom: 17.4, pitch: 50, bearing: 20, maxPitch: 75} : null;
}

/** View showing the whole city. */
export function overview(roads, screenWidth) {
  let west = Infinity, east = -Infinity, south = Infinity, north = -Infinity;
  for (const road of roads) for (const [lon, lat] of road.path) {
    west = Math.min(west, lon); east = Math.max(east, lon);
    south = Math.min(south, lat); north = Math.max(north, lat);
  }
  const latitude = (south + north) / 2, shrink = Math.cos(latitude * Math.PI / 180);
  const zoom = Math.log2(screenWidth * 156543 * shrink / ((east - west) * 111320 * shrink)) - .3;
  return {longitude: (west + east) / 2, latitude, zoom, pitch: 50, bearing: -15, maxPitch: 75};
}
