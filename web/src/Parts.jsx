import {Icon, Logo} from "./Icons.jsx";
import {STATES} from "./platform.js";

/** Icon and word together: the colour is never alone. */
export const Badge = ({state, label}) => <span className={`badge ${state}`}><i aria-hidden="true">{STATES[state].icon}</i>{label ?? STATES[state].label}</span>;

export const Meter = ({value, label}) => <div className={value > .9 ? "meter high" : "meter"} role="meter" aria-label={label}
  aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(value * 100)}><i style={{width: `${Math.min(100, value * 100)}%`}} /></div>;

export function Panel({icon, title, about, extra, className = "", children}) {
  return <section className={`card panel ${className}`}>
    <header className="panel-head"><span className="panel-icon"><Icon name={icon} size={26} /></span><h2>{title}</h2>{about && <p>{about}</p>}{extra && <div className="panel-extra">{extra}</div>}</header>
    {children}
  </section>;
}

/** A row of tools joined by a line. */
export function Path({icon, title, about, nodes, flowing}) {
  return <Panel icon={icon} title={title} about={about}>
    <ol className={flowing ? "path flowing" : "path"}>{nodes.map(node => <li key={node.id}><Node {...node} /></li>)}</ol>
  </Panel>;
}

function Node({id, name, tool, state, value, note, link}) {
  const content = <>
    <div className="node-name"><Logo id={id} size={24} /><span>{name}{tool && <small>{tool}</small>}</span></div>
    <div className="node-value">{value ?? "–"}</div>
    <div className="node-note">{note || "\u00a0"}</div>
    <Badge state={state} />
  </>;
  return link ? <a className={`node ${state}`} href={link} target="_blank" rel="noreferrer">{content}</a> : <div className={`node ${state}`}>{content}</div>;
}

const COLOURS = {problem: "problem", failed: "problem", warning: "warning", starting: "warning", running: "success", success: "success"};

export function EventList({events}) {
  const today = new Date().toDateString();
  if (!events.length) return <p className="muted">Rien pour le moment.</p>;
  return <ul className="events">{events.map(({at, level, text}, i) => {
    const date = new Date(at), hour = date.toLocaleTimeString("fr-FR");
    return <li key={`${at}${text}${i}`} className={COLOURS[level] ?? "info"}><i aria-hidden="true" />
      <time dateTime={date.toISOString()}>{date.toDateString() === today ? hour : `${date.toLocaleDateString("fr-FR", {day: "2-digit", month: "2-digit"})} ${hour.slice(0, 5)}`}</time>
      <span title={text}>{text}</span></li>;
  })}</ul>;
}
