import {useEffect, useState} from "react";
import {formatFactor} from "./format.js";
import {groupAccidents} from "./junction.js";

// Settings that act at once. Buttons show the state sent by the server, not what was clicked.

export function TimeControls({frame, send}) {
  return <section>
    <h2>Temps</h2>
    <div className="row">{[1, 5, 10, 20].map(v =>
      <button key={v} aria-pressed={frame.speed === v} onClick={() => send({action: "set_speed", value: v})}>×{v}</button>)}</div>
    <div className="row"><button onClick={() => send({action: "set_paused", paused: !frame.paused})}>{frame.paused ? "Reprendre" : "Pause"}</button></div>
  </section>;
}

/** Accidents are created in the 3D view, or by a scenario. */
export function Accidents({accidents, now, send}) {
  if (!accidents.length) return null;
  return <section>
    <h2>Accidents en cours</h2>
    <ul className="accidents">{groupAccidents(accidents, now).map(({name, when, vehicles}) => <li key={name + when}>{name}
      <span className="muted">{vehicles > 1 && `${vehicles} véhicules, `}{when}</span></li>)}</ul>
    <div className="row"><button onClick={() => send({action: "clear_accidents"})}>Dégager les accidents</button></div>
  </section>;
}

export function DemandSlider({value, hasCurve, send}) {
  const [asked, setAsked] = useState(null);         // what the hand chose, until the server confirms it
  const [holding, setHolding] = useState(false);

  useEffect(() => {
    if (asked == null || holding) return undefined;
    if (Math.abs(asked - value) < .001) {
      setAsked(null);
      return undefined;
    }
    const timer = setTimeout(() => setAsked(null), 2000);       // no answer: show the real value again
    return () => clearTimeout(timer);
  }, [asked, holding, value]);

  const release = () => {
    if (!holding) return;
    setHolding(false);
    if (!send({action: "set_demand", factor: asked})) setAsked(null);
  };
  const shown = asked ?? value;
  return <section>
    <h2>Demande <span>{formatFactor(shown)}</span></h2>
    <input type="range" min="0" max="3" step="0.1" value={shown} aria-label="Demande"
      onChange={e => { setAsked(+e.target.value); setHolding(true); }} onPointerUp={release} onKeyUp={release} onBlur={release} />
    {hasCurve && <p className="muted">La régler à la main remplace la courbe du scénario jusqu'au redémarrage.</p>}
  </section>;
}
