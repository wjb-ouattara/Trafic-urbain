import {describe, expect, it} from "vitest";
import {FREE, resolveChoice, restartCommand} from "../src/choice.js";

const scenarios = [{id: "rush", name: "Pointe", seed: 42}, {id: "day", name: "Journée", seed: 5}, {id: "bad", name: "bad.yaml", error: "x"}];
const frame = {scenario: "Pointe", scenario_id: "rush", seed: 42};

describe("choice of a scenario", () => {
  it("follows the server until something is changed", () => {
    expect(resolveChoice({}, {scenario: "Journée", scenario_id: "day", seed: 9}, scenarios)).toEqual({chosen: scenarios[1], seed: 9, validSeed: true, changed: false});
    expect(resolveChoice({}, {scenario: null, seed: 42}, scenarios).chosen).toBe(FREE);
  });

  it("takes the seed of the new scenario, unless one was typed", () => {
    expect(resolveChoice({scenario: "day"}, frame, scenarios)).toMatchObject({seed: 5, changed: true});
    expect(resolveChoice({scenario: "day", seed: 7}, frame, scenarios).seed).toBe(7);
    expect(resolveChoice({scenario: "rush"}, frame, scenarios).changed).toBe(false);
  });

  it("refuses bad seeds", () => {
    for (const seed of [NaN, -1, 1.5, 2 ** 31]) expect(resolveChoice({seed}, frame, scenarios).validSeed).toBe(false);
  });

  it("only sends what was changed", () => {
    const command = (draft, f = frame) => restartCommand(draft, resolveChoice(draft, f, scenarios));
    expect(command({})).toEqual({action: "restart"});
    expect(command({seed: 7})).toEqual({action: "restart", seed: 7});
    expect(command({scenario: null})).toEqual({action: "restart", scenario: null, seed: 42});
    // started with a file that is not in the list
    expect(resolveChoice({}, {scenario: "Autre", scenario_id: null, seed: 1}, scenarios)).toMatchObject({chosen: undefined, changed: false});
    expect(command({seed: 7}, {scenario: "Autre", scenario_id: null, seed: 1})).toEqual({action: "restart", seed: 7});
  });
});
