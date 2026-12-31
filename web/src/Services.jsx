import {formatMemory} from "./format.js";
import {Badge, Meter} from "./Overview.jsx";
import {chainText, serviceCards, STEPS} from "./platform.js";

const STEP_STATES = {success: "success", failed: "failed", skipped: "none", running: "starting", upstream_failed: "none"};
const STEP_LABELS = {skipped: "Pas nécessaire", running: "En cours…", upstream_failed: "Pas faite"};

export function Services({state}) {
  const chain = state.services.airflow.figures;
  return <>
    <div className="services">{serviceCards(state).map(service => <Service key={service.id} {...service} />)}</div>
    {chain && <section className="card">
      <header className="title"><h2>Dernière chaîne d'Airflow</h2><p>{chain.run}, {chainText(chain)}</p></header>
      <ol className="steps">{STEPS.map(([id, label]) => {
        const step = chain.steps[id]?.state;
        return <li key={id}>{label}<Badge state={STEP_STATES[step] ?? "none"} label={STEP_LABELS[step] ?? (STEP_STATES[step] ? null : "En attente")} /></li>;
      })}</ol>
    </section>}
  </>;
}

function Service({name, role, state, figures, link, memory_mb: memory, memory_limit_mb: limit, cpu_pct: cpu, errors, problem}) {
  return <section className={`card service ${state}`}>
    <header><h2>{name}</h2><Badge state={state} /></header>
    <p className="muted">{role}</p>
    <dl>
      {figures.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      {cpu != null && <div title="100 % = un cœur du processeur occupé"><dt>Processeur</dt><dd>{Math.round(cpu)} %</dd></div>}
      {memory != null && <div><dt>Mémoire</dt><dd>{formatMemory(memory)}{limit && ` sur ${formatMemory(limit)}`}</dd></div>}
    </dl>
    {limit && <Meter value={memory / limit} label={`Mémoire de ${name}`} />}
    {problem && <p className="problem-text">{problem}</p>}
    {errors.length > 0 && <details><summary>{errors.length > 1 ? `${errors.length} erreurs récentes` : "1 erreur récente"}</summary>
      <ul className="errors">{errors.map((error, i) => <li key={i}>{error.at && <time>{new Date(error.at).toLocaleTimeString("fr-FR")}</time>}{error.text}</li>)}</ul>
    </details>}
    {link && <a className="open" href={link} target="_blank" rel="noreferrer">Ouvrir {name}</a>}
  </section>;
}
