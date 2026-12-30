import {useEffect, useState} from "react";
import {formatClock} from "./format.js";
import {axisTop, compareText, DEMO_SPEED, DEMOS, formatWait, linePath, nearestRow} from "./junction.js";

const HISTORY_PERIOD = 1500;        // ms between two readings of the curves
const WIDTH = 560, HEIGHT = 120, LEFT = 34, RIGHT = 8, TOP = 10, BOTTOM = 20;

/** One click: the scenario starts from zero, fast enough to be shown in five minutes. */
export function Demos({frame, scenarios, send}) {
  const available = DEMOS.filter(demo => scenarios.some(s => s.id === demo.id && !s.error));
  if (!available.length || !frame.junction) return null;
  const start = id => send({action: "restart", scenario: id, seed: scenarios.find(s => s.id === id).seed})
    && send({action: "set_speed", value: DEMO_SPEED});
  return <section>
    <h2>Démonstration</h2>
    <div className="demos">{available.map(({id, label}) =>
      <button key={id} aria-pressed={frame.scenario_id === id} onClick={() => start(id)}>{label}</button>)}</div>
    <p className="muted">5 minutes environ. Un clic repart de zéro.</p>
  </section>;
}

export function Junction({frame, duration}) {
  const [history, setHistory] = useState({now: [], reference: []});

  useEffect(() => {
    let closed = false;
    const read = async () => {
      try {
        const response = await fetch("/api/junction");
        if (response.ok && !closed) setHistory(await response.json());
      } catch { /* disconnected: the next reading will work */ }
    };
    read();
    const timer = setInterval(read, HISTORY_PERIOD);
    return () => {
      closed = true;
      clearInterval(timer);
    };
  }, []);

  const {now, reference} = frame.junction;
  const tiles = [
    ["Voitures à l'arrêt", s => Math.round(s.stopped)],
    ["File la plus longue", s => `${s.queue_m} m`],
    ["Vitesse moyenne", s => s.speed_kmh == null ? "–" : `${Math.round(s.speed_kmh)} km/h`],
    ["Attente par voiture", s => formatWait(s.wait_s)],
  ];
  return <>
    <h2>Carrefour Zerktouni × Roudani</h2>
    <p className="finding">{compareText(frame.junction)}</p>
    <div className="tiles">{tiles.map(([label, show]) => <div key={label}>
      <div className="muted">{label}</div>
      <div className="figure">{now ? show(now) : "–"}</div>
      {reference && <div className="muted">sans accident : {show(reference)}</div>}
    </div>)}</div>
    <Chart history={history} start={frame.clock - frame.t} end={duration} />
  </>;
}

function Chart({history, start, end}) {
  const [hovered, setHovered] = useState(null);         // simulated time under the mouse
  const {now} = history, last = now.at(-1)?.[0] ?? 0;
  const reference = history.reference.filter(row => row[0] <= last);        // the future is not shown
  if (now.length < 2) return null;
  const span = end ?? Math.max(last, 600), top = axisTop(Math.max(...now.map(r => r[1]), ...reference.map(r => r[1])));
  const x = t => LEFT + t / span * (WIDTH - LEFT - RIGHT), y = v => HEIGHT - BOTTOM - v / top * (HEIGHT - TOP - BOTTOM);
  const time = t => formatClock(start + t).slice(0, 5);
  const row = hovered != null && nearestRow(now, hovered), same = row && reference.length ? nearestRow(reference, row[0]) : null;
  const move = event => {
    const box = event.currentTarget.getBoundingClientRect();
    const t = ((event.clientX - box.left) / box.width * WIDTH - LEFT) / (WIDTH - LEFT - RIGHT) * span;
    setHovered(t >= 0 && t <= last + span / 50 ? t : null);
  };
  return <figure>
    <figcaption>
      <span>Voitures à l'arrêt avant le carrefour</span>
      <span className="key"><i /> maintenant</span>
      {reference.length > 0 && <span className="key"><i className="without" /> sans accident</span>}
    </figcaption>
    <div className="plot">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Voitures à l'arrêt au cours du temps" onPointerMove={move} onPointerLeave={() => setHovered(null)}>
        {[0, top / 2, top].map(v => <g key={v}>
          <line className="grid" x1={LEFT} x2={WIDTH - RIGHT} y1={y(v)} y2={y(v)} />
          <text x={LEFT - 6} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>)}
        {[0, .25, .5, .75, 1].map(part => <text key={part} x={x(part * span)} y={HEIGHT - 4} textAnchor={part === 0 ? "start" : part === 1 ? "end" : "middle"}>{time(part * span)}</text>)}
        <path className="line without" d={linePath(reference, x, y)} />
        <path className="line" d={linePath(now, x, y)} />
        {row && <line className="cross" x1={x(row[0])} x2={x(row[0])} y1={TOP} y2={HEIGHT - BOTTOM} />}
        {same && <circle className="without" cx={x(same[0])} cy={y(same[1])} r="4" />}
        {row && <circle cx={x(row[0])} cy={y(row[1])} r="4" />}
      </svg>
      {row && <div className="tip" style={x(row[0]) > WIDTH / 2 ? {right: `${100 - x(row[0]) / WIDTH * 100 + 2}%`} : {left: `${x(row[0]) / WIDTH * 100 + 2}%`}}>
        <b>{time(row[0])}</b><br />{Math.round(row[1])} maintenant{same && <><br />{Math.round(same[1])} sans accident</>}
      </div>}
    </div>
    <details>
      <summary>Voir les valeurs</summary>
      <table>
        <thead><tr><th>Heure</th><th>Maintenant</th><th>Sans accident</th></tr></thead>
        <tbody>{now.filter(r => r[0] % 300 === 0).map(r => <tr key={r[0]}>
          <td>{time(r[0])}</td><td>{Math.round(r[1])}</td><td>{reference.length ? Math.round(nearestRow(reference, r[0])[1]) : "–"}</td></tr>)}</tbody>
      </table>
    </details>
  </figure>;
}
