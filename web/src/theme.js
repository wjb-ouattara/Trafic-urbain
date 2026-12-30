/** Light or dark page. The choice is kept in the browser; the simulation knows nothing about it. */

const KEY = "theme";

// colours of the 3D map, which style.css cannot reach
export const MAP_COLORS = {
  light: {junction: [186, 194, 203], building: [206, 209, 212], emptyRoad: [170, 180, 190], failedSensor: [20, 24, 30],
    sensor: [22, 119, 210], sensorEdge: [255, 255, 255], vehicleShift: -20, ambient: 1.1, tooltip: {background: "#ffffff", color: "#17202a", boxShadow: "0 2px 10px #0003"}},
  dark: {junction: [58, 70, 82], building: [62, 76, 91], emptyRoad: [74, 88, 101], failedSensor: [20, 24, 30],
    sensor: [94, 179, 255], sensorEdge: [225, 240, 255], vehicleShift: 45, ambient: 1.4, tooltip: {background: "#19212a", color: "#eef2f5"}},
};

export function savedTheme(storage = globalThis.localStorage) {
  try {
    return storage.getItem(KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light";             // storage refused by the browser
  }
}

export function applyTheme(theme, storage = globalThis.localStorage) {
  document.documentElement.dataset.theme = theme;
  try {
    storage.setItem(KEY, theme);
  } catch { /* the choice is only lost when the page closes */ }
}
