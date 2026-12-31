import {useEffect} from "react";
import {formatMemory} from "./format.js";
import {Logo} from "./Icons.jsx";
import {Badge, Meter, Panel} from "./Parts.jsx";
import {serviceButtons} from "./actions.js";
import {chainText, learningPath, serviceCards, STEPS} from "./platform.js";

const STEP_STATES = {success: "success", failed: "failed", skipped: "none", running: "starting", upstream_failed: "none"};
const STEP_LABELS = {skipped: "Pas nécessaire", running: "En cours…", upstream_failed: "Pas faite"};

/** chosen: service asked from another page, brought into view. */
export function Services({state, ask, busy, chosen}) {
  useEffect(() => { if (chosen) document.getElementById(`service-${chosen}`)?.scrollIntoView({block: "center"}); }, [chosen]);
  const tools = learningPath(state).filter(tool => TOOLS[tool.id]);
  const chain = state.services.airflow.figures;
  return <>
    <div className="services">{serviceCards(state).map(service => <Service key={service.id} {...service} chosen={service.id === chosen} ask={ask} busy={busy} />)}</div>
    <Panel icon="rocket" title="Outils à la demande" about="Ils travaillent, puis s'arrêtent">
      <ul className="tools">{tools.map(tool => <li key={tool.id}>
        <Logo id={tool.id} /><div><b>{tool.name}</b><span className="muted">{TOOLS[tool.id].about}</span></div>
        <div>{tool.value ?? "–"}<span className="muted">{tool.note}</span></div>
        <button disabled={busy || tool.state === "starting"} onClick={() => ask(TOOLS[tool.id].action)}>{TOOLS[tool.id].label}</button>
      </li>)}</ul>
    </Panel>
    {chain && <Panel icon="flow" title="Dernière chaîne d'Airflow" about={chainText(chain)}>
      <ol className="steps">{STEPS.map(([id, label]) => {
        const step = chain.steps[id]?.state;
        return <li key={id}>{label}<Badge state={STEP_STATES[step] ?? "none"} label={STEP_LABELS[step] ?? (STEP_STATES[step] ? null : "En attente")} /></li>;
      })}</ol>
    </Panel>}
  </>;
}

const TOOLS = {
  airflow: {action: "start_chain", label: "Lancer la chaîne", about: "Une journée de plus, puis un nouveau modèle"},
  spark: {action: "run_spark", label: "Mettre à jour l'historique", about: "Résumé de toutes les journées"},
  dvc: {action: "save_version", label: "Enregistrer une version", about: "Données et modèle, avec un commit"},
};

function Service({id, chosen, name, role, state, stateLabel, ask, busy, figures, link, memory_mb: memory, memory_limit_mb: limit, cpu_pct: cpu, errors, problem}) {
  return <section id={`service-${id}`} className={`card service ${state}${chosen ? " chosen" : ""}`}>
    <header><Logo id={id} /><h2>{name}</h2><Badge state={state} label={stateLabel} /></header>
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
      <button key={action} className={["start", "open_view"].includes(action) ? "green" : ""} disabled={busy} aria-label={`${label} ${name}`} onClick={() => ask(action, action === "open_view" ? null : id)}>{label}</button>)}</div>
  </section>;
}
