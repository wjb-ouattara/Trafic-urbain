import {expect, it} from "vitest";
import {actionTitle, modes, needsConfirmation, resultText, serviceButtons, stepText, warnings} from "../src/actions.js";

const state = (simulator, battery = false) => ({services: {simulator: {state: simulator}}, machine: {on_battery: battery}});

it("offers what makes sense in the present state", () => {
  const labels = (id, s) => serviceButtons(id, s).map(b => b.label);
  expect(labels("kafka", "stopped")).toEqual(["Démarrer"]);
  expect(labels("kafka", "running")).toEqual(["Redémarrer", "Arrêter"]);
  expect(labels("kafka", "problem")).toEqual(["Redémarrer", "Arrêter"]);
  expect(labels("kafka", "unknown")).toEqual([]);
  expect([labels("view", "stopped"), labels("view", "running")]).toEqual([["Ouvrir"], []]);
});

it("asks twice before anything that stops or changes something, and says what is lost", () => {
  expect(["start", "open_view"].map(needsConfirmation)).toEqual([false, false]);
  const asked = ["stop", "restart", ...modes.map(m => m.action), "start_chain", "run_spark", "save_version"];
  expect(asked.every(needsConfirmation)).toBe(true);
  for (const action of asked) expect(warnings(action, "kafka", state("stopped")).every(text => typeof text === "string" && text)).toBe(true);
  expect(warnings("mode_training", null, state("running", true)).join(" ")).toMatch(/ne pourra pas reprendre.*batterie/);
  expect(warnings("mode_training", null, state("stopped")).join(" ")).not.toContain("ne pourra pas reprendre");
  expect(warnings("stop", "kafka", null)[0]).toContain("attendent dans le simulateur");
});

it("names actions and results", () => {
  expect(actionTitle("restart", "prediction")).toBe("Redémarrer la prédiction");
  expect(stepText({what: "stop", service: "mysql"})).toBe("Arrêter MySQL");
  const job = {action: "save_version", state: "success", step: 0, steps: [{what: "version", service: null}]};
  expect(resultText({...job, message: "Saved: fb4abd5 Data version: 32 days"})).toBe("Version fb4abd5 enregistrée.");
  expect(resultText({...job, message: "Nothing new since the last version."})).toContain("Rien de nouveau");
  expect(resultText({...job, state: "failed"})).toBe("Échec à l'étape « Enregistrer la version ».");
});
