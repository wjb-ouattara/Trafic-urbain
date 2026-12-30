import {useEffect, useRef, useState} from "react";
import {CityMap} from "./cityMap.js";
import {connect} from "./connection.js";
import {LiveControls, TimeControls} from "./LiveControls.jsx";
import {ScenarioForm} from "./ScenarioForm.jsx";
import {Status} from "./Status.jsx";
import {applyTheme, savedTheme} from "./theme.js";
import {ViewControls} from "./ViewControls.jsx";

const MESSAGE_DURATION = 4000;

export function App() {
  const container = useRef(null), map = useRef(null), connection = useRef(null), clickMap = useRef(null);
  const [frame, setFrame] = useState(null);
  const [scenarios, setScenarios] = useState([]);
  const [connected, setConnected] = useState(false);
  const [message, setMessage] = useState(null);
  const [clickMode, setClickMode] = useState("accident");
  const [allLanes, setAllLanes] = useState(true);
  const [theme, setTheme] = useState(savedTheme);
  const [hasJunction, setHasJunction] = useState(false);
  const latestTheme = useRef(theme);

  useEffect(() => {
    latestTheme.current = theme;
    applyTheme(theme);
    map.current?.setTheme(theme);
  }, [theme]);

  useEffect(() => {
    connection.current = connect({
      onCity(city, list) {
        map.current?.destroy();
        map.current = new CityMap(container.current, city, latestTheme.current, place => clickMap.current(place));
        setHasJunction(map.current.views.junction != null);
        setScenarios(list);
      },
      onFrame(next) {
        map.current.setFrame(next);
        setFrame(next);
      },
      onMessage: text => setMessage({text}),
      onConnected: setConnected,
    });
    return () => {
      connection.current.close();
      map.current?.destroy();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    if (!message) return undefined;
    const timer = setTimeout(() => setMessage(null), MESSAGE_DURATION);
    return () => clearTimeout(timer);
  }, [message]);

  const send = command => {
    const sent = connection.current.send(command);
    if (!sent) setMessage({text: "Simulation déconnectée : demande non envoyée"});
    return sent;
  };

  // the map keeps one function; it always reads the latest choices
  clickMap.current = ({lon, lat, sensor}) => {
    if (clickMode === "accident") send({action: "create_accident", lon, lat, all_lanes: allLanes});
    else if (sensor && frame) send({action: "set_sensor_failure", road: sensor, failed: !frame.failed_sensors.includes(sensor)});
    else setMessage({text: "Clique sur un capteur (point bleu)"});
  };

  return <>
    <div id="map" ref={container} />
    <aside>
      <Status frame={frame} connected={connected} />
      {frame && <fieldset disabled={!connected}><TimeControls frame={frame} send={send} /></fieldset>}
      {frame && <ViewControls hasJunction={hasJunction} onView={name => map.current?.show(name)} theme={theme} setTheme={setTheme} />}
      <div className="legend" />
      <div className="ends muted"><span>bloqué</span><span>fluide</span></div>
    </aside>
    {frame && <aside className="controls">
      <fieldset disabled={!connected}>
        <ScenarioForm frame={frame} scenarios={scenarios} send={send} />
        <LiveControls frame={frame} send={send} clickMode={clickMode} setClickMode={setClickMode} allLanes={allLanes} setAllLanes={setAllLanes} />
      </fieldset>
    </aside>}
    <div className="credits muted">© contributeurs OpenStreetMap, simulation SUMO</div>
    <div className={message ? "message visible" : "message"} role="status">{message?.text}</div>
  </>;
}
