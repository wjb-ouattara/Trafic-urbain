import {formatError, formatMemory, formatNumber} from "./format.js";
import {modes} from "./actions.js";
import {alerts, conclusion, learningPath, livePath, STATES} from "./platform.js";

/** Icon and word together: the colour is never alone. */
export const Badge = ({state, label}) => <span className={`badge ${state}`}><i aria-hidden="true">{STATES[state].icon}</i>{label ?? STATES[state].label}</span>;

const ALERT_ICONS = {problem: "▲", warning: "▲", info: "i"};

export function Overview({state, ask, busy}) {
  const list = alerts(state), verdict = conclusion(state, list);
  const {machine, services} = state, m = services.mysql.figures, flowing = services.kafka.figures?.per_minute > 0;
  return <>
    <section className={`card verdict ${verdict.level}`}>
      <div className="verdict-text"><i aria-hidden="true">{STATES[verdict.level].icon}</i><h1>{verdict.text}</h1></div>
      <ul className="alerts">{list.map(({level, text}) => <li key={text} className={level}><i aria-hidden="true">{ALERT_ICONS[level]}</i>{text}</li>)}</ul>
      <div className="modes">{modes.map(({action, label, about}) => <button key={action} disabled={busy} onClick={() => ask(action)}><b>{label}</b><small>{about}</small></button>)}</div>
    </section>
    <Path title="En direct" about="Le chemin d'une mesure, du capteur à l'écran" nodes={livePath(state)} flowing={flowing} />
    <section className="tiles">
      <Tile label="Erreur du modèle" value={m?.error != null && formatError(m.error)} note={m?.error != null ? "véhicules en 15 minutes" : "vers 45 minutes simulées"} />
      <Tile label="Erreur de « comme d'habitude »" value={m?.usual_error != null && formatError(m.usual_error)} note="la règle simple à battre" />
      <Tile label="Prévisions vérifiées" value={m?.checked != null && formatNumber(m.checked)} note="comparées au vrai comptage" />
      <Tile label="Mémoire libre" value={machine && formatMemory(machine.memory_free_mb)} note={machine && `sur ${formatMemory(machine.memory_total_mb)} pour les services`}>
        {machine && <Meter value={1 - machine.memory_free_mb / machine.memory_total_mb} label="Mémoire utilisée" />}
      </Tile>
    </section>
    <Path title="Apprentissage" about="Ces outils travaillent, puis s'arrêtent : voici leur dernier résultat" nodes={learningPath(state)} />
  </>;
}

function Path({title, about, nodes, flowing}) {
  return <section className="card">
    <header className="title"><h2>{title}</h2><p>{about}</p></header>
    <ol className={flowing ? "path flowing" : "path"}>{nodes.map(node => <li key={node.id}><Node {...node} /></li>)}</ol>
  </section>;
}

function Node({name, tool, state, value, note, link}) {
  const content = <>
    <div className="node-name">{name}{tool && <small>{tool}</small>}</div>
    <div className="node-value">{value ?? "–"}</div>
    <div className="node-note">{note || "\u00a0"}</div>
    <Badge state={state} />
  </>;
  return link ? <a className={`node ${state}`} href={link} target="_blank" rel="noreferrer">{content}</a> : <div className={`node ${state}`}>{content}</div>;
}

const Tile = ({label, value, note, children}) => <div className="card tile">
  <div className="muted">{label}</div><div className="figure">{value || "–"}</div>{children}<div className="muted">{note}</div>
</div>;

export const Meter = ({value, label}) => <div className={value > .9 ? "meter high" : "meter"} role="meter" aria-label={label}
  aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(value * 100)}><i style={{width: `${Math.min(100, value * 100)}%`}} /></div>;
