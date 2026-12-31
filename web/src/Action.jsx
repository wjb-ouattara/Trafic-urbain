import {useEffect, useRef} from "react";
import {actionTitle, resultText, stepText, warnings} from "./actions.js";
import {Badge} from "./Overview.jsx";

export function ActionDialog({action, service, state, onConfirm, onCancel}) {
  const dialog = useRef(null);
  useEffect(() => dialog.current.showModal(), []);
  return <dialog ref={dialog} onCancel={onCancel} aria-labelledby="asked">
    <h2 id="asked">{actionTitle(action, service)} ?</h2>
    {warnings(action, service, state).map(text => <p key={text}>{text}</p>)}
    <div className="row"><button autoFocus onClick={onCancel}>Annuler</button><button className="primary" onClick={onConfirm}>Confirmer</button></div>
  </dialog>;
}

/** The action in progress, or the result of the last one until it is closed. */
export function JobBar({job, onClose}) {
  const running = job.state === "running";
  return <section className={`card job ${running ? "starting" : job.state}`} role="status">
    <div>
      <h2>{actionTitle(job.action, job.service)}</h2>
      {running ? <ol className="job-steps">{job.steps.map((step, i) => <li key={i} className={i < job.step ? "done" : i === job.step ? "now" : ""}>{stepText(step)}{i === job.step && "…"}</li>)}</ol>
        : <p>{resultText(job)}</p>}
      {job.state === "failed" && job.message && <pre>{job.message}</pre>}
    </div>
    {running ? <Badge state="starting" label="En cours…" /> : <button onClick={onClose}>Fermer</button>}
  </section>;
}
