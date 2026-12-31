import {describe, expect, it} from "vitest";
import {socketAddress} from "../src/connection.js";
import {alerts, conclusion, learningPath, livePath, serviceCards, STATES, STEPS} from "../src/platform.js";

const running = figures => ({state: "running", errors: [], figures});
const steps = (state = "success") => Object.fromEntries(STEPS.map(([id]) => [id, {state, ended: "2026-12-31T02:30:00Z"}]));

/** Everything works; each test then breaks one thing. */
function healthy() {
  return {
    docker: true, simulator_address: "http://localhost:8001",
    machine: {memory_total_mb: 7565, memory_free_mb: 4000, on_battery: false},
    services: {
      simulator: running({scenario: "Matinée", clock: 29000, paused: false, finished: false, speed: 10, actual_speed: 9.9, unity: 1, kafka: "ok", kafka_waiting: 2}),
      kafka: running({messages: 181076, waiting: 12, per_minute: 1500}),
      prediction: running(),
      mysql: running({run: "a", scenario: "Matinée", observations: 9000, predictions: 400, last_clock: 28800, checked: 300, error: 5.3, usual_error: 6.1}),
      grafana: running(),
      airflow: {state: "stopped", errors: [], figures: {run: "day32", state: "success", started: "2026-12-31T02:00:00Z", ended: "2026-12-31T02:32:00Z", steps: steps()}},
      jenkins: {state: "stopped", errors: [], figures: null},
    },
    results: {days: 32, model: {first_day: 1, last_day: 22, at: "2026-12-31T02:32:00Z"}, drift: {verdict: "none", last_day: 32, at: "2026-12-31T02:32:00Z", page: "/drift/day-0032.html"},
      spark: {days: 32, at: "2026-12-30T13:00:00Z"}, version: {commit: "fb4abd5", at: "2026-12-31T02:34:00Z", days: 32}},
  };
}
const texts = state => alerts(state).map(a => a.text).join("\n");

describe("alerts", () => {
  it("says nothing when everything works, even with Airflow and Jenkins stopped", () => {
    expect(alerts(healthy())).toEqual([]);
    expect(conclusion(healthy())).toEqual({level: "running", text: "Toute la chaîne fonctionne"});
  });

  it("explains a Kafka failure and what happens to the measurements", () => {
    const state = healthy();
    state.services.kafka = {state: "stopped", errors: [], figures: null};
    Object.assign(state.services.simulator.figures, {kafka: "unreachable", kafka_waiting: 4200});
    expect(alerts(state)).toHaveLength(1);
    expect(texts(state)).toMatch(/4\s200 messages en attente dans le simulateur, envoyés dès son retour/);
    expect(conclusion(state)).toEqual({level: "problem", text: "1 problème"});
  });

  it("says that a training is running", () => {
    const state = healthy();
    state.services.simulator = {state: "stopped", errors: [], figures: null};
    Object.assign(state.services.airflow, {state: "running"});
    state.services.airflow.figures.state = "running";
    expect(conclusion(state).text).toBe("Un entraînement est en cours");
  });

  it("does not complain once Kafka is back during a pause", () => {
    const state = healthy();
    Object.assign(state.services.simulator.figures, {paused: true, kafka: "unreachable", kafka_waiting: 0});
    expect(alerts(state)).toEqual([]);
  });

  it("notices a stopped prediction or database, and a simulator without Kafka", () => {
    let state = healthy();
    state.services.prediction.state = "stopped";
    expect(texts(state)).toContain("12 messages en attente dans Kafka, rien n'est perdu");
    state = healthy();
    state.services.mysql = {state: "stopped", errors: [], figures: null};
    expect(texts(state)).toContain("MySQL est arrêté");
    state = healthy();
    state.services.simulator.figures.kafka = "off";
    expect(texts(state)).toContain("sans Kafka");
  });

  it("puts the problems first, and does not count simple remarks", () => {
    const state = healthy();
    state.results.days = 33;
    expect(alerts(state).map(a => a.level)).toEqual(["info", "info"]);
    expect(conclusion(state).level).toBe("running");
    state.machine.on_battery = true;
    state.services.grafana.state = "problem";
    expect(alerts(state).map(a => a.level)).toEqual(["problem", "warning", "info", "info"]);
  });

  it("does not take a stopped demo, or a first reading, for a failure", () => {
    const state = healthy();
    for (const name of ["simulator", "kafka", "prediction", "mysql", "grafana"]) state.services[name] = {state: "stopped", errors: [], figures: null};
    expect(alerts(state)).toEqual([]);
    expect(conclusion(state)).toEqual({level: "stopped", text: "La démo est arrêtée"});
    for (const name in state.services) state.services[name] = {state: "unknown", errors: [], figures: null};
    Object.assign(state, {docker: null, machine: null, results: null});
    expect(alerts(state)).toEqual([]);
    expect(conclusion(state).level).toBe("unknown");
    expect([...livePath(state), ...learningPath(state), ...serviceCards(state)].every(n => STATES[n.state])).toBe(true);
  });
});

describe("learning tools", () => {
  const find = (state, id) => learningPath(state).find(n => n.id === id);

  it("shows results, never a tool that works and stops as running", () => {
    expect(learningPath(healthy()).map(n => n.state)).toEqual(Array(6).fill("success"));
    expect(find(healthy(), "evidently").link).toBe("/drift/day-0032.html");
  });

  it("shows refused data, a drift, a kept model and data not saved", () => {
    const state = healthy();
    Object.assign(state.services.airflow.figures.steps, {check_day: {state: "failed", ended: "2026-12-31T02:30:00Z"}, replace_model: {state: "skipped"}});
    state.results.drift.verdict = "data";
    state.results.days = 33;
    expect(find(state, "pandera")).toMatchObject({state: "failed", value: "Données refusées"});
    expect(find(state, "evidently")).toMatchObject({state: "warning", value: "Le trafic a changé"});
    expect(find(state, "model").note).toContain("gardé");
    expect(find(state, "dvc").state).toBe("warning");
    expect(find(state, "spark").value).toBe("32 journées sur 33");
    expect(texts(state)).toContain("Contrôler la journée");
  });

  it("counts the steps of a running chain", () => {
    const state = healthy(), chain = state.services.airflow.figures;
    Object.assign(chain, {state: "running", ended: null});
    chain.steps = {...steps(null), choose_day: {state: "success"}, simulate_day: {state: "running"}};
    expect(find(state, "airflow")).toMatchObject({state: "starting", value: "1/9 étapes"});
    expect(find(state, "pandera").state).toBe("none");
  });
});

it("only opens the page of a service that runs, and asks the simulator for no map", () => {
  const cards = serviceCards(healthy());
  expect(cards.find(c => c.id === "grafana").link).toContain(":3001");
  expect(cards.find(c => c.id === "airflow").link).toBeNull();
  expect(cards.find(c => c.id === "view").state).toBe("running");
  expect(socketAddress("http://localhost:8001")).toBe("ws://localhost:8001/ws?client=react&view=summary");
});
