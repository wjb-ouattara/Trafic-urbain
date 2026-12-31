import {afterEach, expect, it, vi} from "vitest";
import {connect} from "../src/connection.js";

class FakeSocket {
  static OPEN = 1;
  constructor() { this.readyState = 1; FakeSocket.last = this; }
  close() {}
}
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

it("shows the figures without waiting for the scenarios, and asks for these until they come", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("WebSocket", FakeSocket);
  const answers = [{ok: false}, {ok: true, json: async () => ["rush"]}];
  vi.stubGlobal("fetch", vi.fn(async () => answers.shift()));
  const seen = [];
  const connection = connect("http://localhost:8001", {onConnected: v => seen.push(v), onFrame: f => seen.push(f.t), onScenarios: list => seen.push(list), onMessage() {}});
  FakeSocket.last.onopen();
  FakeSocket.last.onmessage({data: '{"type":"frame","t":5}'});
  expect(seen).toEqual([true, 5]);
  await vi.advanceTimersByTimeAsync(2100);
  expect(seen).toEqual([true, 5, ["rush"]]);
  await vi.advanceTimersByTimeAsync(10000);
  expect(fetch).toHaveBeenCalledTimes(2);
  connection.close();
});
