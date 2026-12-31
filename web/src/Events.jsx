import {allEvents} from "./history.js";
import {EventList, Panel} from "./Parts.jsx";
import {alerts} from "./platform.js";

export function Events({state, history}) {
  const list = alerts(state);
  return <div className="events-page">
    <Panel icon="bell" title="À regarder maintenant">
      {list.length ? <ul className="alerts">{list.map(({level, text}) => <li key={text} className={level}><i aria-hidden="true">{level === "info" ? "i" : "▲"}</i>{text}</li>)}</ul>
        : <p className="muted">Rien à signaler.</p>}
    </Panel>
    <Panel icon="events" title="Tous les événements" about="Changements vus depuis l'ouverture de la page, derniers résultats et erreurs des services">
      <EventList events={allEvents(state, history).slice(0, 100)} />
    </Panel>
  </div>;
}
