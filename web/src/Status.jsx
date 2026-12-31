import {describeState, formatClock, formatNumber} from "./format.js";

export function Status({frame, connected}) {
  const rows = frame ? [
    ["Véhicules", formatNumber(frame.stats.vehicles)],
    ["Vitesse moyenne", `${formatNumber(frame.stats.mean_speed_kmh)} km/h`],
    ["À l'arrêt", formatNumber(frame.stats.stopped)],
    ["Véhicules accidentés", formatNumber(frame.accidents.length)],
    ["Capteurs en panne", formatNumber(frame.failed_sensors.length)],
    ["Mesures reçues", formatNumber(frame.stats.observations)],
    ["Déblocages forcés", formatNumber(frame.stats.teleports), "Véhicules coincés plus de 10 min que SUMO a déplacés"],
  ] : [];
  return <header>
    <div className="clock">{frame ? formatClock(frame.clock) : "--:--:--"}</div>
    <div className="scenario">{frame && `${frame.scenario ?? "Simulation libre"}, graine ${frame.seed}`}</div>
    <div className={connected ? "muted" : "warning"}>
      {!connected ? "Pas de connexion au serveur, nouvelle tentative…" : frame ? describeState(frame) : "Connecté, en attente du trafic…"}
    </div>
    <dl>{rows.map(([label, value, help]) => <div key={label} title={help}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
  </header>;
}
