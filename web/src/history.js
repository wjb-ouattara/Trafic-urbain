/** What the page itself has seen since it was opened: the control centre keeps no history. Nothing is invented here. */
import {alerts, serviceCards, STATES} from "./platform.js";

const KEEP = 600_000;            // ms of curves
const MAX_CHANGES = 60;
const KEY = "history";

export const EMPTY = {samples: [], changes: [], states: {}};

/** Figures of one reading, for the curves. */
export function sample(state, now) {
  const services = Object.values(state.services), {machine} = state;
  return {
    t: now,
    running: serviceCards(state).filter(s => s.state === "running").length,
    cpu: services.reduce((sum, s) => sum + (s.cpu_pct ?? 0), 0),
    memory: machine ? machine.memory_total_mb - machine.memory_free_mb : null,
    alerts: alerts(state).filter(a => a.level !== "info").length,
    messages: state.services.kafka.figures?.per_minute ?? null,
  };
}

const STATE_TEXTS = {running: "en marche", starting: "démarre", stopped: "arrêté", problem: "ne répond pas normalement"};
const simulation = figures => !figures ? null : figures.finished ? "terminée" : figures.paused ? "en pause" : "en route";

/** Adds a reading: a point on the curves, and one line per change seen since the previous reading. */
export function record(history, state, now) {
  const states = {...history.states}, changes = [];
  for (const {id, name, state: current} of serviceCards(state)) {
    if (current === "unknown") continue;
    if (states[id] && states[id] !== current) changes.push({at: now, level: current, text: `${name} : ${id === "view" ? STATES[current].label.toLowerCase() : STATE_TEXTS[current]}`});
    states[id] = current;
  }
  const run = simulation(state.services.simulator.figures);
  if (run && states.run && states.run !== run) changes.push({at: now, level: run === "en route" ? "running" : "info", text: `Simulation ${run}`});
  if (run) states.run = run;
  return {
    states,
    changes: [...changes, ...history.changes].slice(0, MAX_CHANGES),
    samples: [...history.samples.filter(s => now - s.t < KEEP), sample(state, now)],
  };
}

/** Dated facts given by the services: latest results and errors. */
export function knownEvents({services, results}) {
  const list = [], add = (at, level, text) => at && list.push({at: Date.parse(at), level, text});
  const chain = services.airflow.figures, build = services.jenkins.figures, r = results ?? {};
  if (chain?.ended) add(chain.ended, chain.state === "success" ? "success" : "failed", `Chaîne Airflow ${chain.state === "success" ? "réussie" : "échouée"}`);
  if (build?.result) add(build.at, build.result === "SUCCESS" ? "success" : "failed", `Jenkins : construction n° ${build.build} ${build.result === "SUCCESS" ? "réussie" : "échouée"}`);
  add(r.spark?.at, "success", `Spark a résumé ${r.spark?.days} journées`);
  add(r.version?.at, "success", `DVC : version ${r.version?.commit} enregistrée`);
  add(r.model?.at, "success", "Modèle LightGBM enregistré");
  add(r.drift?.at, r.drift?.verdict === "none" ? "success" : "warning", `Evidently : ${r.drift?.verdict === "none" ? "pas de dérive" : "dérive à regarder"}`);
  for (const {name, errors} of serviceCards({services, results}))
    for (const error of errors) add(error.at, "problem", `${name} : ${error.text}`);
  return list;
}

export const allEvents = (state, history) => [...history.changes, ...knownEvents(state)].sort((a, b) => b.at - a.at);

/** Kept when the page is loaded again in the same tab. */
export function savedHistory(now, storage = globalThis.sessionStorage) {
  try {
    const saved = JSON.parse(storage.getItem(KEY));
    if (saved?.samples?.length && now - saved.samples.at(-1).t < 60_000) return saved;
  } catch { /* refused or damaged: start again */ }
  return EMPTY;
}

export function saveHistory(history, storage = globalThis.sessionStorage) {
  try {
    storage.setItem(KEY, JSON.stringify(history));
  } catch { /* only lost when the page is loaded again */ }
}
