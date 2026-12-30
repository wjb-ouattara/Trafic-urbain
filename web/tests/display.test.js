import {describe, expect, it} from "vitest";
import {describeState, formatClock, formatDuration} from "../src/format.js";
import {flowColor, interpolateVehicles, junctionView, overview, vehicleFootprint} from "../src/geometry.js";
import {savedTheme} from "../src/theme.js";

describe("map", () => {
  it("draws a vehicle behind its front bumper", () => {
    const south = vehicleFootprint({lon: 0, lat: 0, angle: 0, type: "car"});
    expect(Math.max(...south.map(p => p[1]))).toBeCloseTo(0, 9);
    expect(Math.min(...south.map(p => p[1])) * 110574).toBeCloseTo(-4.6, 3);
    const west = vehicleFootprint({lon: 0, lat: 0, angle: 90, type: "car"});
    expect(Math.min(...west.map(p => p[0])) * 111320).toBeCloseTo(-4.6, 3);
  });

  it("moves smoothly, turns the short way, and jumps when SUMO moves a vehicle far away", () => {
    const before = new Map([["a", ["a", 0, 0, 350, 30, "car"]], ["b", ["b", 0, 0, 0, 30, "car"]]]);
    const [a, b, c] = interpolateVehicles([["a", .001, 0, 10, 30, "car"], ["b", .1, 0, 0, 30, "car"], ["c", .2, 0, 0, 30, "car"]], before, .5);
    expect(a.lon).toBeCloseTo(.0005);
    expect(a.angle).toBe(360);
    expect([b.lon, c.lon]).toEqual([.1, .2]);
  });

  it("colours the traffic from red to green, and grey without vehicle", () => {
    expect(flowColor(0)).toEqual([229, 72, 77, 255]);
    expect(flowColor(1)).toEqual([63, 185, 132, 255]);
    expect(flowColor(-1, 210)).toEqual([74, 88, 101, 210]);
  });

  it("opens on the main junction only when the city has it", () => {
    expect(junctionView([[[-7.6297, 33.5856]]]).zoom).toBeGreaterThan(16);
    expect(junctionView([[[2.35, 48.85]]])).toBeNull();
  });

  it("shows the whole city", () => {
    const view = overview([{path: [[-7.65, 33.57], [-7.61, 33.6]]}], 1400);
    expect(view.longitude).toBeCloseTo(-7.63);
    expect(view.latitude).toBeCloseTo(33.585);
    expect(view.zoom).toBeGreaterThan(13);
    expect(view.zoom).toBeLessThan(16);
  });
});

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

  it("describes the state", () => {
    const frame = {finished: false, paused: false, actual_speed: 9.8, accidents: [{started_at: null}]};
    expect(describeState(frame)).toBe("Vitesse réelle ×9,8, accident en attente de place");
    expect(describeState({...frame, paused: true})).toBe("En pause");
    expect(describeState({...frame, finished: true, paused: true})).toBe("Scénario terminé");
  });
});
