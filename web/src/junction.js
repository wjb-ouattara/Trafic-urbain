/** Figures of the main junction: texts and chart coordinates. No drawing here, so that it can be tested alone. */

export const DEMOS = [
  {id: "demo_normal", label: "Trafic normal"},
  {id: "demo_rush_hour", label: "Heure de pointe"},
  {id: "demo_accident", label: "Accident"},
];
export const DEMO_SPEED = 10;

const MESSAGES = {
  computing: "Calcul de la même simulation sans accident…",
  changed: "Demande réglée à la main : plus de comparaison jusqu'au redémarrage",
  failed: "La simulation sans accident n'a pas pu être calculée",
  none: "Lance une démonstration pour comparer avec et sans accident",
};
const SIMILAR = 3;          // vehicles: a smaller difference comes from chance

/** One sentence: what the accident changes right now. */
export function compareText({now, reference, reference_state: state}) {
  if (state !== "ready") return MESSAGES[state];
  if (!now || !reference) return "Premières mesures en cours…";
  const difference = Math.round(now.stopped - reference.stopped);
  if (Math.abs(difference) < SIMILAR) return "Presque autant de voitures à l'arrêt que sans accident";
  return `${Math.abs(difference)} voitures à l'arrêt de ${difference > 0 ? "plus" : "moins"} que sans accident`;
}

export function formatWait(seconds) {
  if (seconds == null) return "–";
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${String(Math.round(seconds % 60)).padStart(2, "0")}`;
}

/** Round top of the vertical axis, so that it does not move at every new value. */
export const axisTop = highest => [20, 50, 100, 150, 200, 300, 500, 1000].find(top => highest <= top) ?? Math.ceil(highest / 1000) * 1000;

/** Rows [t, stopped, ...] of /api/junction -> SVG path. */
export const linePath = (rows, x, y) => rows.map((row, i) => `${i ? "L" : "M"}${x(row[0]).toFixed(1)} ${y(row[1]).toFixed(1)}`).join("");

/** Row measured closest to this time, or undefined. */
export const nearestRow = (rows, t) => rows.reduce((best, row) => !best || Math.abs(row[0] - t) < Math.abs(best[0] - t) ? row : best, undefined);

/** One line per street: an accident across several lanes holds several vehicles. */
export function groupAccidents(accidents, now) {
  const groups = new Map();
  for (const a of accidents) {
    const name = a.name || "Rue sans nom";
    const when = a.started_at == null ? "attend une place" : `dégagé dans ${Math.max(1, Math.ceil((a.started_at + a.duration - now) / 60))} min simulées`;
    const group = groups.get(name + when) ?? {name, when, vehicles: 0};
    group.vehicles++;
    groups.set(name + when, group);
  }
  return [...groups.values()];
}
