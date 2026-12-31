import {describe, expect, it} from "vitest";
import {allEvents, EMPTY, knownEvents, record, savedHistory} from "../src/history.js";
import {nextStep} from "../src/platform.js";

const off = () => ({state: "stopped", errors: [], figures: null});
const state = (change = {}) => ({
  docker: true, machine: {memory_total_mb: 8000, memory_free_mb: 5000, on_battery: false}, results: null,
  services: {simulator: off(), kafka: off(), prediction: off(), mysql: off(), grafana: off(), airflow: off(), jenkins: off(), ...change},
});
const on = (figures = null) => ({state: "running", errors: [], cpu_pct: 4.5, figures});

describe("history", () => {
  it("says nothing at the first reading, then one line per change", () => {
    const first = record(EMPTY, state(), 1000);
    expect(first.changes).toEqual([]);
    const second = record(first, state({kafka: on({messages: 5, waiting: 0, per_minute: 120})}), 3000);
    expect(second.changes).toEqual([{at: 3000, level: "running", text: "Kafka : en marche"}]);
    expect(record(second, state({kafka: on()}), 5000).changes).toHaveLength(1);
    expect(second.samples.map(s => [s.running, s.cpu, s.memory, s.messages])).toEqual([[0, 0, 3000, null], [1, 4.5, 3000, 120]]);
  });

  it("does not take a service not read yet for a change", () => {
    const before = record(EMPTY, state({kafka: on()}), 0);
    const unread = record(before, state({kafka: {...off(), state: "unknown"}}), 1);
    expect(record(unread, state({kafka: on()}), 2).changes).toEqual([]);
  });

  it("follows the simulation and forgets the points after ten minutes", () => {
    const run = change => state({simulator: on({paused: false, finished: false, unity: 0, ...change})});
    const history = record(record(EMPTY, run({paused: true}), 0), run(), 700_000);
    expect(history.changes[0].text).toBe("Simulation en route");
    expect(history.samples).toHaveLength(1);
  });

  it("puts dated results and changes in order, and invents no date", () => {
    const now = state();
    expect(knownEvents(now)).toEqual([]);
    now.results = {days: 33, spark: {days: 33, at: "2026-12-31T09:00:00Z"}};
    now.services.jenkins.figures = {build: 3, result: "FAILURE", at: "2026-12-30T19:00:00Z"};
    const history = {changes: [{at: Date.parse("2026-12-31T10:00:00Z"), level: "stopped", text: "Kafka : arrêté"}]};
    expect(allEvents(now, history).map(e => e.text)).toEqual(["Kafka : arrêté", "Spark a résumé 33 journées", "Jenkins : construction n° 3 échouée"]);
  });

  it("starts again after a long absence or damaged storage", () => {
    const saved = {...EMPTY, samples: [{t: 1000}]}, storage = {getItem: () => JSON.stringify(saved)};
    expect(savedHistory(2000, storage)).toEqual(saved);
    expect(savedHistory(500_000, storage)).toBe(EMPTY);
    expect(savedHistory(0, {getItem: () => "{"})).toBe(EMPTY);
  });
});

describe("next step", () => {
  it("follows the simulation", () => {
    expect(nextStep(state()).title).toBe("Prêt à démarrer");
    const title = figures => nextStep(state({simulator: on(figures)})).title;
    expect([title({finished: true}), title({paused: true}), title({clock: 25200})]).toEqual(["Scénario terminé", "Prêt à lancer la simulation", "La simulation est en route"]);
  });
});
