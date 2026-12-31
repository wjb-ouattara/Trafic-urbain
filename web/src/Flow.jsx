import {formatError, formatNumber} from "./format.js";
import {Path} from "./Parts.jsx";
import {learningPath, livePath} from "./platform.js";

export function Flow({state}) {
  const m = state.services.mysql.figures;
  return <>
    <Path icon="flow" title="En direct" about="Le chemin d'une mesure, du capteur à l'écran" nodes={livePath(state)} flowing={state.services.kafka.figures?.per_minute > 0} />
    <section className="facts">
      <Fact label="Erreur du modèle" value={m?.error != null && formatError(m.error)} note={m?.error != null ? "véhicules en 15 minutes" : "vers 45 minutes simulées"} />
      <Fact label="Erreur de « comme d'habitude »" value={m?.usual_error != null && formatError(m.usual_error)} note="la règle simple à battre" />
      <Fact label="Prévisions vérifiées" value={m?.checked != null && formatNumber(m.checked)} note="comparées au vrai comptage" />
    </section>
    <Path icon="learn" title="Apprentissage" about="Ces outils travaillent, puis s'arrêtent : voici leur dernier résultat" nodes={learningPath(state)} />
  </>;
}

const Fact = ({label, value, note}) => <div className="card fact"><div>{label}</div><div className="kpi-value">{value || "–"}</div><div className="muted">{note}</div></div>;
