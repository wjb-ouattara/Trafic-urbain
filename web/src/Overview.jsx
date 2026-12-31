import {modes, serviceButtons} from "./actions.js";
import {Area, Ring} from "./Charts.jsx";
import {formatMemory, formatNumber} from "./format.js";
import {allEvents} from "./history.js";
import {Icon, Logo} from "./Icons.jsx";
import {Badge, EventList, Panel, Path} from "./Parts.jsx";
import {alerts, conclusion, learningPath, nextStep, serviceCards} from "./platform.js";

const COLOURS = {green: "#1fdc8c", blue: "#2490ff", violet: "#9260ff", red: "#ff4757", orange: "#ffb020", grey: "#7f8db0"};
const LIVE = ["simulator", "kafka", "prediction", "mysql", "grafana"];
const HEADLINES = {running: "Opérationnel", warning: "À regarder", problem: "Problème", starting: "Démarrage…", stopped: "À l'arrêt", unknown: "Lecture…"};
const LEVEL_COLOURS = {running: "green", warning: "orange", starting: "orange", problem: "red", stopped: "grey", unknown: "grey"};
const RING_ICONS = {running: "check", warning: "bell", problem: "bell", starting: "refresh", stopped: "stop", unknown: "clock"};
const REPOSITORY = "https://github.com/wjb-ouattara/Trafic-urbain/actions";

// the services give their use in hundredths of a core; this page is opened on the same PC
const CORES = navigator.hardwareConcurrency || 1;
const percent = n => `${Math.round(n)} %`;
const cores = cpu => `${(cpu / 100).toLocaleString("fr-FR", {maximumFractionDigits: 1})} cœur${cpu >= 200 ? "s" : ""} sur ${CORES}`;

export function Overview({state, history, ask, busy, refresh, readAt}) {
  const list = alerts(state), verdict = conclusion(state, list), cards = serviceCards(state);
  const curve = key => history.samples.map(s => ({t: s.t, value: s[key]}));
  const {machine, results} = state, last = history.samples.at(-1);
  const used = machine && machine.memory_total_mb - machine.memory_free_mb;
  const serious = list.filter(a => a.level !== "info");
  return <>
    <section className="kpis">
      <Kpi icon={RING_ICONS[verdict.level]} color={LEVEL_COLOURS[verdict.level]} label="Services en marche" value={last?.running ?? "–"} unit={`/ ${cards.length}`} note={verdict.text} points={curve("running")} />
      <Kpi icon="cpu" color="blue" label="Processeur" value={last ? formatNumber(Math.round(last.cpu / CORES)) : "–"} unit="%" note={last && cores(last.cpu)} points={curve("cpu")} />
      <Kpi icon="data" color="violet" label="Mémoire utilisée" value={used != null ? formatMemory(used) : "–"} note={machine && `sur ${formatMemory(machine.memory_total_mb)} pour les services`} points={curve("memory")} />
      <Kpi icon="bell" color="red" label="Alertes actives" value={serious.length} note={serious.length ? "détail à droite" : "rien à signaler"} points={curve("alerts")} />
    </section>
    <div className="middle">
      <Panel icon="cube" title="Services de la plateforme" className="infrastructure" extra={<>
        <span className="read-at"><Icon name="clock" size={18} />Dernière lecture : {readAt ? new Date(readAt).toLocaleTimeString("fr-FR") : "–"}</span>
        <button className="blue" onClick={refresh}><Icon name="refresh" size={16} />Actualiser</button></>}>
        <ServiceTable cards={cards} spark={learningPath(state).find(tool => tool.id === "spark")} ask={ask} busy={busy} />
      </Panel>
      <GlobalState verdict={verdict} list={list} cards={cards} state={state} points={curve("messages")} />
    </div>
    <div className="bottom">
      <Controls state={state} ask={ask} busy={busy} />
      <Panel icon="bars" title="Ressources système">
        <div className="resources">
          <div className="gauge"><Ring value={last && last.cpu / 100 / CORES} color={COLOURS.blue} label="Processeur des services"><b>{last ? percent(last.cpu / CORES) : "–"}</b></Ring><span>Processeur</span><small>de tout le PC</small></div>
          <div className="gauge"><Ring value={machine && used / machine.memory_total_mb} color={COLOURS.violet} label="Mémoire utilisée"><b>{machine ? percent(used / machine.memory_total_mb * 100) : "–"}</b></Ring><span>Mémoire</span><small>{machine ? `${formatMemory(machine.memory_free_mb)} libres` : "\u00a0"}</small></div>
          <div className="stock">
            <div className="stock-title"><Icon name="data" size={26} /><div>Données produites<b>{results?.days != null ? `${formatNumber(results.days)} journées` : "–"}</b></div></div>
            <small>Mémoire utilisée, depuis l'ouverture de la page</small>
            <Area points={curve("memory")} color={COLOURS.blue} label="Mémoire utilisée au cours du temps" format={v => formatMemory(Math.round(v))} width={240} height={90} dots />
          </div>
        </div>
      </Panel>
      <Panel icon="events" title="Événements récents" extra={<a className="button" href="#evenements">Voir tout<Icon name="arrow" size={15} /></a>}>
        <EventList events={allEvents(state, history).slice(0, 6)} />
      </Panel>
    </div>
    <Path icon="learn" title="Apprentissage" about="Ces outils travaillent, puis s'arrêtent : voici leur dernier résultat" nodes={learningPath(state)} />
  </>;
}

const Kpi = ({icon, color, label, value, unit, note, points}) => <div className={`card kpi ${color}`}>
  <span className="kpi-icon"><Icon name={icon} size={34} solid={icon === "stop"} /></span>
  <div className="kpi-text"><div>{label}</div><div className="kpi-value">{value}{unit && <small> {unit}</small>}</div><div className="kpi-note">{note || "\u00a0"}</div></div>
  <Area points={points} color={COLOURS[color]} label={`${label} depuis l'ouverture de la page`} fromZero={["Services en marche", "Alertes actives"].includes(label)} />
</div>;

const KINDS = {
  simulator: "Trafic, avec SUMO", kafka: "Transport des messages", prediction: "Modèle LightGBM", mysql: "Base de données", grafana: "Tableaux de bord",
  view: "Unity", airflow: "Chaîne automatique", jenkins: "Tests et construction",
};

function ServiceTable({cards, spark, ask, busy}) {
  return <table className="service-table">
    <thead><tr><th>Service</th><th className="about">Description</th><th>État</th><th className="now">En ce moment</th><th>Actions</th></tr></thead>
    <tbody>
      {cards.map(card => {
        const buttons = serviceButtons(card.id, card.state), first = buttons.find(b => ["start", "open_view"].includes(b.action));
        const [label, value] = card.figures[0] ?? (card.memory_mb != null ? ["Mémoire", formatMemory(card.memory_mb)] : []);
        const run = action => ask(action, action === "open_view" ? null : card.id);
        return <Row key={card.id} id={card.id} name={card.name} kind={KINDS[card.id]} about={card.role} pill={<Badge state={card.state} label={card.stateLabel} />} label={label} value={value}>
          {first ? <button className="green" disabled={busy} aria-label={`${first.label} ${card.name}`} onClick={() => run(first.action)}><Icon name="play" size={13} solid />{first.label}</button>
            : <a className="button" href={`#services/${card.id}`} aria-label={`Détails de ${card.name}`}>Détails</a>}
          <Menu name={card.name}>
            {first && <a href={`#services/${card.id}`}>Détails</a>}
            {card.link && <a href={card.link} target="_blank" rel="noreferrer">Ouvrir {card.name}</a>}
            {buttons.filter(b => b !== first).map(b => <button key={b.action} disabled={busy} onClick={() => run(b.action)}>{b.label}</button>)}
          </Menu>
        </Row>;
      })}
      <Row id="spark" name="Spark" kind="Calcul sur l'historique" about="Résume toutes les journées, puis s'arrête" pill={<span className="badge demand"><i aria-hidden="true">●</i>À la demande</span>} label={spark.note} value={spark.value}>
        <button disabled={busy} onClick={() => ask("run_spark")}>Lancer</button><Menu name="Spark"><a href="#services">Détails</a></Menu>
      </Row>
      <Row id="github" name="GitHub Actions" kind="Tests en ligne" about="Vérifie le projet à chaque envoi du code" pill={<span className="badge demand"><i aria-hidden="true">●</i>Externe</span>} label="résultats sur GitHub" value="À chaque envoi">
        <a className="button" href={REPOSITORY} target="_blank" rel="noreferrer">Ouvrir</a><span className="menu-space" />
      </Row>
    </tbody>
  </table>;
}

const Row = ({id, name, kind, about, pill, label, value, children}) => <tr>
  <td><div className="who"><Logo id={id} /><div><b>{name}</b><small>{kind}</small></div></div></td>
  <td className="about">{about}</td><td>{pill}</td>
  <td className="now">{value ? <><b>{value}</b><small>{label}</small></> : "–"}</td>
  <td><div className="row-actions">{children}</div></td>
</tr>;

/** Closes when the keyboard or the mouse goes elsewhere. */
const Menu = ({name, children}) => <details className="menu" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}
  onClick={e => { if (e.target.closest("a,button")) e.currentTarget.open = false; }}>
  <summary aria-label={`Autres actions pour ${name}`}><Icon name="more" size={18} /></summary><div>{children}</div>
</details>;

function GlobalState({verdict, list, cards, state, points}) {
  const color = COLOURS[LEVEL_COLOURS[verdict.level]], running = cards.filter(c => LIVE.includes(c.id) && c.state === "running").length;
  const m = state.services.mysql.figures;
  return <Panel icon="shield" title="État global du système" className={`global ${verdict.level}`}>
    <div className="global-top">
      <Ring full value={running / LIVE.length} color={color} label={`${running} services sur ${LIVE.length} en marche pour la démo`}><Icon name={RING_ICONS[verdict.level]} size={46} /></Ring>
      <div><h3 style={{color}}>{HEADLINES[verdict.level]}</h3><p>{verdict.text}.</p><p className="muted">{running} sur {LIVE.length} pour la démo</p></div>
    </div>
    {list.length > 0 && <ul className="alerts">{list.slice(0, 3).map(({level, text}) => <li key={text} className={level}><i aria-hidden="true">{level === "info" ? "i" : "▲"}</i>{text}</li>)}
      {list.length > 3 && <li className="info"><i /><a href="#evenements">Voir les {list.length} points</a></li>}</ul>}
    <div className="global-facts">
      <div><Icon name="data" size={24} /><div>Mesures reçues<b>{m?.observations != null ? formatNumber(m.observations) : "–"}</b></div></div>
      <div><Icon name="forecast" size={24} /><div>Prévisions faites<b>{m?.predictions != null ? formatNumber(m.predictions) : "–"}</b></div></div>
    </div>
    <div className="global-chart"><small>Messages par minute dans Kafka, depuis l'ouverture de la page</small>
      <Area points={points} color={COLOURS.green} label="Messages par minute dans Kafka" format={v => formatNumber(Math.round(v))} width={360} height={90} dots fromZero /></div>
  </Panel>;
}

function Controls({state, ask, busy}) {
  const next = nextStep(state), view = serviceCards(state).find(c => c.id === "view");
  const tile = (color, icon, {action, label, about}, disabled) => <button key={action} className={`big ${color}`} disabled={busy || disabled} onClick={() => ask(action)}>
    <Icon name={icon} size={30} solid={["play", "stop"].includes(icon)} /><b>{label}</b><small>{about}</small></button>;
  const [demo, training, stop] = modes;
  const Banner = next.link ? "a" : "div";
  return <Panel icon="rocket" title="Contrôles de l'environnement">
    <div className="tiles4">
      {tile("green", "play", demo)}{tile("red", "stop", stop)}{tile("blue", "learn", training)}
      {tile("violet", "view", {action: "open_view", label: "Vue 3D", about: view.state === "running" ? "Déjà ouverte" : "Ouvrir la ville"}, view.state === "running")}
    </div>
    <Banner className="next" href={next.link}><span><Icon name="info" size={22} /></span><div><b>{next.title}</b><small>{next.text}</small></div>{next.link && <Icon name="arrow" size={20} />}</Banner>
  </Panel>;
}
