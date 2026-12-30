import {useEffect, useRef, useState} from "react";
import {CityMap} from "./cityMap.js";
import {connect} from "./connection.js";
import {Demos, Junction} from "./Junction.jsx";
import {LiveControls, TimeControls} from "./LiveControls.jsx";
import {ScenarioForm} from "./ScenarioForm.jsx";
import {Status} from "./Status.jsx";
import {applyTheme, savedTheme} from "./theme.js";
import {ViewControls} from "./ViewControls.jsx";

const MESSAGE_DURATION = 4000;

const NARROW = "(max-width: 1080px)";        // no room for a panel between the two others

function useNarrow() {
  const [narrow, setNarrow] = useState(() => matchMedia(NARROW).matches);
  useEffect(() => {
    const query = matchMedia(NARROW), update = () => setNarrow(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return narrow;
}

export function App() {
  const panel = useRef(null), container = useRef(null), map = useRef(null), connection = useRef(null), clickMap = useRef(null);
  const [frame, setFrame] = useState(null);
  const [scenarios, setScenarios] = useState([]);
  const [connected, setConnected] = useState(false);
  const [message, setMessage] = useState(null);
  const [clickMode, setClickMode] = useState("accident");
  const [allLanes, setAllLanes] = useState(true);
  const [theme, setTheme] = useState(savedTheme);
  const [hasJunction, setHasJunction] = useState(false);
  const latestTheme = useRef(theme);
  const narrow = useNarrow();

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
        map.current.setHiddenBottom(panel.current?.offsetHeight ?? 0);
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

  const hasPanel = !narrow && frame?.junction != null;
  useEffect(() => {
    if (!hasPanel) {
      map.current?.setHiddenBottom(0);
      return undefined;
    }
    const observer = new ResizeObserver(() => map.current?.setHiddenBottom(panel.current.offsetHeight));
    observer.observe(panel.current);
    return () => observer.disconnect();
  }, [hasPanel]);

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

  const junction = frame?.junction && <Junction frame={frame} duration={scenarios.find(s => s.id === frame.scenario_id)?.duration} />;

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
        <Demos frame={frame} scenarios={scenarios} send={send} />
        {narrow && junction && <section>{junction}</section>}
        <ScenarioForm frame={frame} scenarios={scenarios} send={send} />
        <LiveControls frame={frame} send={send} clickMode={clickMode} setClickMode={setClickMode} allLanes={allLanes} setAllLanes={setAllLanes} />
      </fieldset>
    </aside>}
    {!narrow && junction && <aside className="junction" ref={panel}>{junction}</aside>}
    <div className="credits muted">© contributeurs OpenStreetMap, simulation SUMO</div>
    <div className={message ? "message visible" : "message"} role="status">{message?.text}</div>
  </>;
}
