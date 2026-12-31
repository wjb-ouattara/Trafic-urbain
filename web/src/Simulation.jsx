import {useEffect, useRef, useState} from "react";
import {connect} from "./connection.js";
import {Demos, Junction} from "./Junction.jsx";
import {Accidents, DemandSlider, TimeControls} from "./LiveControls.jsx";
import {ScenarioForm} from "./ScenarioForm.jsx";
import {Status} from "./Status.jsx";

const MESSAGE_DURATION = 4000;

export function Simulation({simulator}) {
  const connection = useRef(null);
  const [frame, setFrame] = useState(null);
  const [scenarios, setScenarios] = useState([]);
  const [connected, setConnected] = useState(null);       // null: first attempt
  const [message, setMessage] = useState(null);

  useEffect(() => {
    connection.current = connect(simulator, {
      onScenarios: setScenarios, onFrame: setFrame, onMessage: text => setMessage({text}), onConnected: setConnected,
    });
    return () => connection.current.close();
  }, [simulator]);

  useEffect(() => {
    if (!message) return undefined;
    const timer = setTimeout(() => setMessage(null), MESSAGE_DURATION);
    return () => clearTimeout(timer);
  }, [message]);

  const send = command => {
    const sent = connection.current.send(command);
    if (!sent) setMessage({text: "Simulateur déconnecté : demande non envoyée"});
    return sent;
  };

  return <>
    {!frame ? <section className="card empty">
      {connected === false ? <><h2>Le simulateur est arrêté</h2><p>Lance start_demo.bat : cette page se connectera toute seule.</p></>
        : <p>Connexion au simulateur…</p>}
    </section> : <fieldset disabled={!connected} className="simulation">
      <div className="card"><Status frame={frame} connected={connected} /><TimeControls frame={frame} send={send} /></div>
      <div className="card">
        {frame.junction ? <Junction frame={frame} duration={scenarios.find(s => s.id === frame.scenario_id)?.duration} /> : <p className="muted">Cette ville n'a pas de carrefour suivi.</p>}
        <Accidents accidents={frame.accidents} now={frame.t} send={send} />
      </div>
      <div className="card">
        <Demos frame={frame} scenarios={scenarios} send={send} />
        <ScenarioForm frame={frame} scenarios={scenarios} send={send} />
        <DemandSlider value={frame.stats.demand_factor} hasCurve={frame.scenario != null} send={send} />
      </div>
    </fieldset>}
    <div className={message ? "message visible" : "message"} role="status">{message?.text}</div>
  </>;
}
