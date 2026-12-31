import {useEffect, useRef, useState} from "react";
import {ActionDialog, JobBar} from "./Action.jsx";
import {Overview} from "./Overview.jsx";
import {needsConfirmation} from "./actions.js";
import {Services} from "./Services.jsx";
import {Simulation} from "./Simulation.jsx";
import {applyTheme, savedTheme} from "./theme.js";

const PERIOD = 2000;
const PAGES = [["", "Vue d'ensemble"], ["services", "Services"], ["simulation", "Simulation"]];
const currentPage = () => PAGES.find(([id]) => id === location.hash.slice(1))?.[0] ?? "";

/** State of all the services, read every 2 seconds. Null until the first answer, and when the control centre is stopped. */
function useServices() {
  const [state, setState] = useState(null), [lost, setLost] = useState(false);
  const again = useRef(() => {});
  useEffect(() => {
    let timer, closed = false;
    const read = async () => {
      clearTimeout(timer);
      let answer = null;
      try {
        const response = await fetch("/api/state", {signal: AbortSignal.timeout(5000)});
        if (response.ok) answer = await response.json();
      } catch { /* stopped: said on the page */ }
      if (closed) return;
      clearTimeout(timer);
      setState(answer);
      setLost(!answer);
      timer = setTimeout(read, PERIOD);
    };
    again.current = read;
    read();
    return () => {
      closed = true;
      clearTimeout(timer);
    };
  }, []);
  return [state, lost, again];
}

export function App() {
  const [state, lost, again] = useServices();
  const [asked, setAsked] = useState(null);                // {action, service}, until it is confirmed or forgotten
  const [refused, setRefused] = useState(null), [seen, setSeen] = useState(null);     // job whose result was closed
  const [page, setPage] = useState(currentPage);
  const [theme, setTheme] = useState(savedTheme);
  const [simulator, setSimulator] = useState(null);        // kept: the simulation page must not restart with each reading
  useEffect(() => applyTheme(theme), [theme]);
  useEffect(() => { if (state) setSimulator(state.simulator_address); }, [state]);
  useEffect(() => {
    const change = () => setPage(currentPage());
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);

  const launch = async (action, service) => {
    setAsked(null);
    setRefused(null);
    try {
      const response = await fetch("/api/actions", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({action, service})});
      if (!response.ok) setRefused(response.status === 409 ? "Une autre action est déjà en cours." : "Cette action a été refusée.");
    } catch {
      setRefused("Le centre de contrôle ne répond pas : rien n'a été lancé.");
    }
    again.current();
  };
  const ask = (action, service = null) => needsConfirmation(action) ? setAsked({action, service}) : launch(action, service);
  const old = useRef();                     // a result that was there before the page was opened is not news
  if (state && old.current === undefined) old.current = state.job && state.job.state !== "running" ? state.job.started : null;
  const job = state?.job, busy = job?.state === "running";

  return <>
    <header className="top">
      <div className="brand">Trafic urbain<small>Casablanca, centre de contrôle</small></div>
      <nav>{PAGES.map(([id, label]) => <a key={id} href={`#${id}`} aria-current={page === id ? "page" : undefined}>{label}</a>)}</nav>
      <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? "Thème clair" : "Thème sombre"}</button>
    </header>
    <main>
      {refused && <section className="card job failed" role="alert"><p>{refused}</p><button onClick={() => setRefused(null)}>Fermer</button></section>}
      {job && job.started !== seen && job.started !== old.current && <JobBar job={job} onClose={() => setSeen(job.started)} />}
      {lost && <section className="card empty"><h2>Le centre de contrôle ne répond plus</h2><p>Lance start_demo.bat. La simulation, elle, n'est pas touchée.</p></section>}
      {page === "simulation" ? simulator && <Simulation simulator={simulator} />
        : state ? page === "services" ? <Services state={state} ask={ask} busy={busy} /> : <Overview state={state} ask={ask} busy={busy} />
          : !lost && <section className="card empty"><p>Lecture des services…</p></section>}
    </main>
    {asked && <ActionDialog {...asked} state={state} onConfirm={() => launch(asked.action, asked.service)} onCancel={() => setAsked(null)} />}
    <footer className="muted">© contributeurs OpenStreetMap, simulation SUMO</footer>
  </>;
}
