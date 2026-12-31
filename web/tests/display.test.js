import {describe, expect, it} from "vitest";
import {describeState, formatClock, formatDate, formatDuration, formatMemory, plural} from "../src/format.js";
import {axisTop, compareText, formatWait, groupAccidents, linePath, nearestRow} from "../src/junction.js";
import {savedTheme} from "../src/theme.js";

describe("theme", () => {
  it("is light unless dark was chosen, even when the browser refuses storage", () => {
    expect(savedTheme({getItem: () => null})).toBe("light");
    expect(savedTheme({getItem: () => "dark"})).toBe("dark");
    expect(savedTheme({getItem() { throw new Error("refused"); }})).toBe("light");
  });
});

describe("texts", () => {
  it("formats times", () => {
    expect(formatClock(25200)).toBe("07:00:00");
    expect(formatClock(86400 + 61)).toBe("00:01:01");
    expect([300, 7200, 86400, 5400].map(formatDuration)).toEqual(["5 min", "2 h", "24 h", "1 h 30 min"]);
  });

  it("formats dates, memory and plurals", () => {
    const now = new Date(2026, 11, 31, 9, 0);
    expect(formatDate(new Date(2026, 11, 31, 2, 5), now)).toBe("aujourd'hui à 02:05");
    expect(formatDate(new Date(2026, 11, 30, 23, 59), now)).toBe("hier à 23:59");
    expect(formatDate(new Date(2026, 11, 28, 9, 0), now)).toBe("28 déc. à 09:00");
    expect([formatMemory(956), formatMemory(7565)]).toEqual(["956 Mo", "7,4 Go"]);
    expect([plural(0, "point"), plural(1, "point"), plural(2, "point")]).toEqual(["0 point", "1 point", "2 points"]);
  });

  it("describes the state", () => {
    const frame = {finished: false, paused: false, actual_speed: 9.8, accidents: [{started_at: null}]};
    expect(describeState(frame)).toBe("Vitesse réelle ×9,8, accident en attente de place");
    expect(describeState({...frame, paused: true})).toBe("En pause");
    expect(describeState({...frame, finished: true, paused: true})).toBe("Scénario terminé");
  });
});

describe("junction", () => {
  const sample = stopped => ({t: 900, stopped, queue_m: 80, speed_kmh: 10, wait_s: 70});

  it("says what the accident changes, and only when the comparison is fair", () => {
    const state = (a, b) => compareText({now: sample(a), reference: sample(b), reference_state: "ready"});
    expect(state(97.6, 5.2)).toBe("92 voitures à l'arrêt de plus que sans accident");
    expect(state(5, 9)).toBe("4 voitures à l'arrêt de moins que sans accident");
    expect(state(6.4, 5)).toContain("Presque autant");
    expect(compareText({now: sample(90), reference: null, reference_state: "changed"})).toContain("plus de comparaison");
    expect(compareText({now: null, reference: null, reference_state: "ready"})).toContain("Premières mesures");
  });

  it("groups the vehicles of one accident", () => {
    const a = {name: "Zerktouni", started_at: 100, duration: 600};
    expect(groupAccidents([a, a, {...a, started_at: null}, {name: "", started_at: 0, duration: 60}], 160)).toEqual([
      {name: "Zerktouni", when: "dégagé dans 9 min simulées", vehicles: 2}, {name: "Zerktouni", when: "attend une place", vehicles: 1},
      {name: "Rue sans nom", when: "dégagé dans 1 min simulées", vehicles: 1}]);
  });

  it("formats waiting times and draws the curve", () => {
    expect([null, 8, 426].map(formatWait)).toEqual(["–", "8 s", "7 min 06"]);
    expect([3, 20, 103, 2300].map(axisTop)).toEqual([20, 20, 150, 3000]);
    expect(linePath([[10, 1], [20, 3]], t => t, v => 10 - v)).toBe("M10.0 9.0L20.0 7.0");
    expect(nearestRow([[10, 1], [20, 3]], 17)).toEqual([20, 3]);
    expect(nearestRow([], 17)).toBeUndefined();
  });
});
