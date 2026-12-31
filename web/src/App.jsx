import {useEffect, useRef, useState} from "react";
import {ActionDialog, JobBar} from "./Action.jsx";
import {needsConfirmation} from "./actions.js";
import city from "./city.jpg";
import {Events} from "./Events.jsx";
import {Flow} from "./Flow.jsx";
import {record, savedHistory, saveHistory} from "./history.js";
import {Icon, Skyline} from "./Icons.jsx";
import {Overview} from "./Overview.jsx";
import {Services} from "./Services.jsx";
import {Simulation} from "./Simulation.jsx";

const PERIOD = 2000;
const PAGES = [["", "Vue d'ensemble", "home"], ["services", "Services", "services"], ["simulation", "Simulation", "simulation"], ["flux", "Flux de données", "flow"], ["evenements", "Événements", "events"]];
/** "#services/kafka": the page, then what to show in it. */
const currentPage = () => {
  const [id, detail] = location.hash.slice(1).split("/");
  return PAGES.some(([known]) => known === id) ? {id, detail} : {id: ""};
};

/** State of all the services, read every 2 seconds. Null until the first answer, and when the control centre is stopped. */
function useServices() {
  const [state, setState] = useState(null), [lost, setLost] = useState(false);
  const [history, setHistory] = useState(() => savedHistory(Date.now()));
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
      if (answer) setHistory(before => record(before, answer, Date.now()));
      timer = setTimeout(read, PERIOD);
    };
    again.current = read;
    read();
    return () => {
      closed = true;
      clearTimeout(timer);
    };
  }, []);
  useEffect(() => saveHistory(history), [history]);
  return {state, lost, again, history};
}

export function App() {
  const {state, lost, again, history} = useServices();
  const [asked, setAsked] = useState(null);                // {action, service}, until it is confirmed or forgotten
  const [refused, setRefused] = useState(null), [seen, setSeen] = useState(null);     // job whose result was closed
  const [page, setPage] = useState(currentPage);
  const [simulator, setSimulator] = useState(null);        // kept: the simulation page must not restart with each reading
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

  const props = {state, ask, busy, history};
  const view = {
    "": () => <Overview {...props} refresh={() => again.current()} readAt={history.samples.at(-1)?.t} />,
    services: () => <Services {...props} chosen={page.detail} />, flux: () => <Flow {...props} />, evenements: () => <Events {...props} />,
  }[page.id];

  return <>
    <aside className="side">
      <div className="brand"><Skyline /><b>Plateforme intelligente<br />de trafic urbain</b><small>Simuler • Prévoir • Décider</small></div>
      <nav>{PAGES.map(([id, label, icon]) => <a key={id} href={`#${id}`} title={label} aria-current={page.id === id ? "page" : undefined}><Icon name={icon} size={26} /><span>{label}</span></a>)}</nav>
      <div className="side-foot"><div className="city" style={{backgroundImage: `url(${city})`}} /><p>Ville intelligente.<br />Meilleures décisions.</p></div>
    </aside>
    <div className="content">
      <header className="top">
        <span className="pulse"><Icon name="pulse" size={58} /></span>
        <div className="top-title"><h1>Centre de contrôle</h1><p>Supervision et gestion de la plateforme de simulation</p></div>
        <span className="environment"><i aria-hidden="true" />Environnement : Casablanca</span>
        <Connection state={state} lost={lost} />
        <span className="avatar" title="wjb-ouattara">WJ</span>
      </header>
      <main>
        {refused && <section className="card job failed" role="alert"><p>{refused}</p><button onClick={() => setRefused(null)}>Fermer</button></section>}
        {job && job.started !== seen && job.started !== old.current && <JobBar job={job} onClose={() => setSeen(job.started)} />}
        {lost && <section className="card empty"><h2>Le centre de contrôle ne répond plus</h2><p>Lance start_demo.bat. La simulation, elle, n'est pas touchée.</p></section>}
        {page.id === "simulation" ? simulator && <Simulation simulator={simulator} />
          : state ? view() : !lost && <section className="card empty"><p>Lecture des services…</p></section>}
      </main>
      <footer className="muted">© contributeurs OpenStreetMap, simulation SUMO</footer>
    </div>
    {asked && <ActionDialog {...asked} state={state} onConfirm={() => launch(asked.action, asked.service)} onCancel={() => setAsked(null)} />}
  </>;
}

function Connection({state, lost}) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);
  return <div className={`connection ${lost ? "problem" : state ? "running" : "unknown"}`}><i aria-hidden="true" /><div><b>{lost ? "Déconnecté" : state ? "Connecté" : "Connexion…"}</b>
    <small>{now.toLocaleDateString("fr-FR", {day: "numeric", month: "short", year: "numeric"})} • {now.toLocaleTimeString("fr-FR")}</small></div></div>;
}
