/** Texts of the buttons, of the confirmations and of the steps. The server holds the list of what may be done. */

const NAMES = {
  simulator: "le simulateur", kafka: "Kafka", prediction: "la prédiction", mysql: "MySQL", grafana: "Grafana", airflow: "Airflow", jenkins: "Jenkins",
};

export const modes = [
  {action: "mode_demo", label: "Mode Démo", about: "Simulation, prévisions, vue 3D"},
  {action: "mode_training", label: "Mode Entraînement", about: "Airflow et une chaîne complète"},
  {action: "stop_all", label: "Tout arrêter", about: "Les données sont gardées"},
];
const TITLES = {
  ...Object.fromEntries(modes.map(({action, label}) => [action, label])), open_view: "Ouvrir la vue 3D", start_chain: "Lancer la chaîne d'Airflow",
  run_spark: "Mettre à jour l'historique avec Spark", save_version: "Enregistrer une version avec DVC",
};
const VERBS = {start: "Démarrer", stop: "Arrêter", restart: "Redémarrer"};

export const actionTitle = (action, service) => TITLES[action] ?? `${VERBS[action]} ${NAMES[service]}`;

/** What can be done with a service in its present state. */
export function serviceButtons(id, state) {
  const button = action => ({action, label: VERBS[action]});
  if (id === "view") return state === "running" ? [] : [{action: "open_view", label: "Ouvrir"}];
  if (state === "stopped") return [button("start")];
  if (state === "running" || state === "problem") return [button("restart"), button("stop")];
  return state === "starting" ? [button("stop")] : [];
}

/** Starting one service disturbs nothing. Everything else is asked twice. */
export const needsConfirmation = action => !["start", "open_view"].includes(action);

const LOSES_RUN = "La simulation en cours s'arrête et ne pourra pas reprendre. Ses mesures sont gardées.";
const CONSEQUENCES = {
  simulator: LOSES_RUN,
  kafka: "La simulation continue. Les mesures attendent dans le simulateur et partent au retour de Kafka.",
  prediction: "Les mesures attendent dans Kafka. La prédiction reprendra où elle en était.",
  mysql: "Les prévisions attendent son retour, et Grafana ne montre plus rien en attendant.",
  grafana: "Seules les courbes disparaissent. Aucune donnée n'est touchée.",
  airflow: "Refusé si une chaîne est en cours.",
  jenkins: "Une construction en cours serait perdue.",
};

/** What the person must know before confirming: a list of sentences. */
export function warnings(action, service, state) {
  const simulating = state?.services.simulator.state === "running", battery = state?.machine?.on_battery;
  const list = {
    mode_demo: ["Démarre Kafka, MySQL, Grafana, le simulateur, la prédiction et la vue 3D. Ce qui tourne déjà n'est pas touché.", "Arrête Airflow et Jenkins, pour libérer de la mémoire."],
    mode_training: [simulating && LOSES_RUN, "Démarre Airflow, puis une chaîne complète : une journée de plus dans tes données, et un nouveau modèle s'il est meilleur.", state?.services.simulator.figures?.unity > 0 && "La vue 3D reste ouverte : ferme-la pour libérer de la mémoire.", "Compte 10 à 35 minutes, PC branché."],
    stop_all: [simulating && LOSES_RUN, "Arrête tous les services, sauf cette page et la vue 3D. Aucune donnée n'est supprimée."],
    start_chain: ["Ajoute une journée à tes données, et remplace le modèle si le nouveau est meilleur.", "Compte 10 à 35 minutes, PC branché.", simulating && "La simulation tourne aussi : tout sera plus lent."],
    run_spark: ["Résume toutes les journées, puis s'arrête. Une à trois minutes.", simulating && "La simulation tourne aussi : elle peut ralentir."],
    save_version: ["Crée un commit Git avec les empreintes des données et du modèle, et copie les données dans la sauvegarde.", "Rien n'est envoyé sur GitHub."],
  }[action] ?? [CONSEQUENCES[service]];
  return [...list, battery && ["mode_training", "start_chain", "run_spark"].includes(action) && "Le PC est sur batterie : ce sera beaucoup plus lent."].filter(Boolean);
}

export function stepText({what, service}) {
  return {
    docker: "Vérifier Docker", check: "Vérifier qu'aucune chaîne n'est en cours", view: "Ouvrir la vue 3D", chain: "Lancer la chaîne",
    spark: "Résumer les journées avec Spark", version: "Enregistrer la version",
  }[what] ?? `${VERBS[what]} ${NAMES[service]}`;
}

/** "Nothing new..." and "Saved: 1a2b3c4 ..." come from versions/manage.sh. */
export function resultText(job) {
  if (job.state === "failed") return `Échec à l'étape « ${stepText(job.steps[job.step])} ».`;
  if (job.action === "save_version") {
    const saved = /Saved: (\w+)/.exec(job.message ?? "");
    return saved ? `Version ${saved[1]} enregistrée.` : "Rien de nouveau depuis la dernière version.";
  }
  if (job.steps.some(step => step.what === "chain")) return "La chaîne est lancée. Ses étapes apparaissent bientôt dans l'onglet Services.";
  if (job.action === "mode_demo") return "Tout est prêt. La simulation attend en pause : onglet Simulation, bouton Reprendre.";
  return "C'est fait.";
}
