import {useEffect, useState} from "react";
import {Overview} from "./Overview.jsx";
import {Services} from "./Services.jsx";
import {Simulation} from "./Simulation.jsx";
import {applyTheme, savedTheme} from "./theme.js";

const PERIOD = 2000;
const PAGES = [["", "Vue d'ensemble"], ["services", "Services"], ["simulation", "Simulation"]];
const currentPage = () => PAGES.find(([id]) => id === location.hash.slice(1))?.[0] ?? "";

/** State of all the services, read every 2 seconds. Null until the first answer, and when the control centre is stopped. */
function useServices() {
  const [state, setState] = useState(null), [lost, setLost] = useState(false);
  useEffect(() => {
    let timer, closed = false;
    const read = async () => {
      let answer = null;
      try {
        const response = await fetch("/api/state", {signal: AbortSignal.timeout(5000)});
        if (response.ok) answer = await response.json();
      } catch { /* stopped: said on the page */ }
      if (closed) return;
      setState(answer);
      setLost(!answer);
      timer = setTimeout(read, PERIOD);
    };
    read();
    return () => {
      closed = true;
      clearTimeout(timer);
    };
  }, []);
  return [state, lost];
}

export function App() {
  const [state, lost] = useServices();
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

  return <>
    <header className="top">
      <div className="brand">Trafic urbain<small>Casablanca, centre de contrôle</small></div>
      <nav>{PAGES.map(([id, label]) => <a key={id} href={`#${id}`} aria-current={page === id ? "page" : undefined}>{label}</a>)}</nav>
      <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? "Thème clair" : "Thème sombre"}</button>
    </header>
    <main>
      {lost && <section className="card empty"><h2>Le centre de contrôle ne répond plus</h2><p>Lance start_demo.bat. La simulation, elle, n'est pas touchée.</p></section>}
      {page === "simulation" ? simulator && <Simulation simulator={simulator} />
        : state ? page === "services" ? <Services state={state} /> : <Overview state={state} />
          : !lost && <section className="card empty"><p>Lecture des services…</p></section>}
    </main>
    <footer className="muted">© contributeurs OpenStreetMap, simulation SUMO</footer>
  </>;
}
