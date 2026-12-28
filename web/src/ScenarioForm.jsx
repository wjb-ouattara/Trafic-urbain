import {useEffect, useRef, useState} from "react";
import {FREE, resolveChoice, restartCommand} from "./choice.js";
import {formatClock, formatDuration} from "./format.js";

/** Settings that need a new start. Nothing is sent before "Appliquer et redémarrer" is confirmed. */
export function ScenarioForm({frame, scenarios, send}) {
  const [draft, setDraft] = useState({});
  const [confirming, setConfirming] = useState(false);
  const previousTime = useRef(frame.t);

  // the simulation went back to zero, here or from another screen: show what the server runs now
  useEffect(() => {
    if (frame.t < previousTime.current) {
      setDraft({});
      setConfirming(false);
    }
    previousTime.current = frame.t;
  }, [frame.t]);

  const choice = resolveChoice(draft, frame, scenarios), {chosen, seed, validSeed, changed} = choice;
  const edit = change => {
    setDraft(change);
    setConfirming(false);
  };
  const apply = () => {
    send(restartCommand(draft, choice));
    setConfirming(false);
  };

  return <section>
    <h2>Simulation</h2>
    <label>Scénario
      <select value={chosen ? chosen.id ?? "" : "other"} onChange={e => edit({scenario: e.target.value || null})}>
        {!chosen && <option value="other" disabled>{frame.scenario}</option>}
        <option value="">Simulation libre</option>
        {scenarios.map(s => <option key={s.id} value={s.id} disabled={!!s.error}>{s.error ? `${s.name} (fichier invalide)` : s.name}</option>)}
      </select>
    </label>
    {chosen && <p className="muted">
      {chosen.description}
      {chosen !== FREE && <><br />Départ à {formatClock(chosen.start_time).slice(0, 5)}, durée {formatDuration(chosen.duration)}</>}
    </p>}
    <label>Graine du hasard
      <input type="number" min="0" step="1" value={Number.isNaN(seed) ? "" : seed} aria-invalid={!validSeed}
        onChange={e => edit({...draft, seed: e.target.valueAsNumber})} />
    </label>
    {!validSeed && <p className="warning">Nombre entier positif attendu</p>}
    {changed && validSeed && <p className="warning">Choix pas encore appliqué</p>}
    {confirming ? <>
      <p>La simulation en cours s'arrête et repart de zéro. Ses données restent enregistrées.</p>
      <div className="row"><button className="primary" onClick={apply}>Confirmer</button><button onClick={() => setConfirming(false)}>Annuler</button></div>
    </> : <div className="row">
      <button className={changed ? "primary" : ""} disabled={!validSeed} onClick={() => setConfirming(true)}>{changed ? "Appliquer et redémarrer" : "Redémarrer"}</button>
      {changed && <button className="small" onClick={() => edit({})}>Oublier</button>}
    </div>}
  </section>;
}
