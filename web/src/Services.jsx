import {formatMemory} from "./format.js";
import {Badge, Meter} from "./Overview.jsx";
import {serviceButtons} from "./actions.js";
import {chainText, learningPath, serviceCards, STEPS} from "./platform.js";

const STEP_STATES = {success: "success", failed: "failed", skipped: "none", running: "starting", upstream_failed: "none"};
const STEP_LABELS = {skipped: "Pas nécessaire", running: "En cours…", upstream_failed: "Pas faite"};

export function Services({state, ask, busy}) {
  const tools = learningPath(state).filter(tool => TOOLS[tool.id]);
  const chain = state.services.airflow.figures;
  return <>
    <div className="services">{serviceCards(state).map(service => <Service key={service.id} {...service} ask={ask} busy={busy} />)}</div>
    <section className="card">
      <header className="title"><h2>Outils à la demande</h2><p>Ils travaillent, puis s'arrêtent</p></header>
      <ul className="tools">{tools.map(tool => <li key={tool.id}>
        <div><b>{tool.name}</b><span className="muted">{TOOLS[tool.id].about}</span></div>
        <div>{tool.value ?? "–"}<span className="muted">{tool.note}</span></div>
        <button disabled={busy || tool.state === "starting"} onClick={() => ask(TOOLS[tool.id].action)}>{TOOLS[tool.id].label}</button>
      </li>)}</ul>
    </section>
    {chain && <section className="card">
      <header className="title"><h2>Dernière chaîne d'Airflow</h2><p>{chainText(chain)}</p></header>
      <ol className="steps">{STEPS.map(([id, label]) => {
        const step = chain.steps[id]?.state;
        return <li key={id}>{label}<Badge state={STEP_STATES[step] ?? "none"} label={STEP_LABELS[step] ?? (STEP_STATES[step] ? null : "En attente")} /></li>;
      })}</ol>
    </section>}
  </>;
}

const TOOLS = {
  airflow: {action: "start_chain", label: "Lancer la chaîne", about: "Une journée de plus, puis un nouveau modèle"},
  spark: {action: "run_spark", label: "Mettre à jour l'historique", about: "Résumé de toutes les journées"},
  dvc: {action: "save_version", label: "Enregistrer une version", about: "Données et modèle, avec un commit"},
};

function Service({id, name, role, state, stateLabel, ask, busy, figures, link, memory_mb: memory, memory_limit_mb: limit, cpu_pct: cpu, errors, problem}) {
  return <section className={`card service ${state}`}>
    <header><h2>{name}</h2><Badge state={state} label={stateLabel} /></header>
    <p className="muted">{role}</p>
    <dl>
      {figures.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      {cpu != null && <div title="100 % = un cœur du processeur occupé"><dt>Processeur</dt><dd>{Math.round(cpu)} %</dd></div>}
      {memory != null && <div><dt>Mémoire</dt><dd>{formatMemory(memory)}{limit && ` sur ${formatMemory(limit)}`}</dd></div>}
    </dl>
    {limit && <Meter value={memory / limit} label={`Mémoire de ${name}`} />}
    {problem && <p className="problem-text">{problem}</p>}
    {errors.length > 0 && <details><summary>{errors.length > 1 ? `${errors.length} erreurs` : "1 erreur"} {errors[0].at ? "depuis 30 minutes" : "depuis le démarrage"}</summary>
      <ul className="errors">{errors.map((error, i) => <li key={i}>{error.at && <time>{new Date(error.at).toLocaleTimeString("fr-FR")}</time>}{error.text}</li>)}</ul>
    </details>}
    {link && <a className="open" href={link} target="_blank" rel="noreferrer">Ouvrir {name}</a>}
    <div className="row buttons">{serviceButtons(id, state).map(({action, label}) =>
      <button key={action} disabled={busy} aria-label={`${label} ${name}`} onClick={() => ask(action, action === "open_view" ? null : id)}>{label}</button>)}</div>
  </section>;
}
