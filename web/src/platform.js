/** What the page says about the services: texts and links only, no drawing, so that it can be tested alone. */
import {formatClock, formatDate, formatError, formatFactor, formatMemory, formatNumber, plural} from "./format.js";

export const STATES = {
  running: {label: "En marche", icon: "●"},
  starting: {label: "Démarre…", icon: "◐"},
  stopped: {label: "Arrêté", icon: "○"},
  problem: {label: "Problème", icon: "▲"},
  unknown: {label: "Pas encore lu", icon: "…"},
  // tools that work, then stop
  success: {label: "Réussi", icon: "✓"},
  warning: {label: "À regarder", icon: "▲"},
  failed: {label: "Échec", icon: "✕"},
  none: {label: "Jamais lancé", icon: "○"},
};

export const STEPS = [
  ["choose_day", "Choisir la journée"], ["simulate_day", "Simuler la journée"], ["check_day", "Contrôler la journée"],
  ["build_table", "Construire la table"], ["check_table", "Contrôler la table"], ["check_drift", "Chercher une dérive"],
  ["train_model", "Entraîner le modèle"], ["compare_models", "Comparer les modèles"], ["replace_model", "Remplacer le modèle"],
];
const VERDICTS = {
  none: ["success", "Pas de dérive"], data: ["warning", "Le trafic a changé"], model: ["warning", "Le modèle se trompe plus"],
};
const LINKS = {
  mysql: null, kafka: null,
  grafana: "http://localhost:3001/d/traffic", airflow: "http://localhost:8080", jenkins: "http://localhost:8081",
};

const clock = seconds => formatClock(seconds).slice(0, 5);
const on = service => service.state === "running";

/** Services that stay on: name, role, state and useful figures. */
export function serviceCards({services}) {
  const {simulator, kafka, prediction, mysql, grafana, airflow, jenkins} = services;
  const s = simulator.figures, k = kafka.figures, m = mysql.figures, a = airflow.figures, j = jenkins.figures;
  const card = (id, name, role, figures) => ({id, name, role, link: on(services[id]) ? LINKS[id] : null, ...services[id], figures: figures.filter(Boolean)});
  return [
    card("simulator", "Simulateur", "Calcule tout le trafic avec SUMO", s ? [
      ["Scénario", s.scenario ?? "Simulation libre"],
      s.clock != null && ["Heure simulée", clock(s.clock)],
      s.speed != null && ["Vitesse réelle", s.paused ? "en pause" : `${formatFactor(s.actual_speed)} sur ×${s.speed}`],
    ] : []),
    card("kafka", "Kafka", "Transporte les mesures des capteurs", k ? [
      ["Messages gardés", formatNumber(k.messages)],
      ["Débit", k.per_minute == null ? "–" : `${formatNumber(k.per_minute)} par minute`],
      ["En attente de lecture", formatNumber(k.waiting)],
    ] : []),
    card("prediction", "Prédiction", "Prévoit les 15 prochaines minutes", m?.run ? [
      ["Prévisions faites", formatNumber(m.predictions)],
      ["Dernière à", m.last_clock == null ? "–" : `${clock(m.last_clock)} (heure simulée)`],
      m.error != null && ["Erreur moyenne", `${formatError(m.error)} véhicules`],
    ] : []),
    card("mysql", "MySQL", "Garde les mesures et les prévisions", m?.run ? [
      ["Mesures de la simulation", formatNumber(m.observations)],
      ["Prévisions vérifiées", formatNumber(m.checked)],
    ] : []),
    card("grafana", "Grafana", "Montre les courbes du trafic", []),
    {id: "view", name: "Vue 3D", role: "Montre la ville et crée les accidents", state: !on(simulator) || s?.unity == null ? "unknown" : s.unity ? "running" : "stopped",
      stateLabel: !on(simulator) || s?.unity == null ? "Simulateur arrêté" : s.unity ? "Connectée" : "Pas connectée", errors: [], figures: []},
    card("airflow", "Airflow", "Enchaîne les étapes de l'apprentissage", a ? [
      ["Dernière chaîne", chainText(a)], a.ended && ["Terminée", formatDate(a.ended)],
    ] : []),
    card("jenkins", "Jenkins", "Teste et construit la vue 3D", j ? [
      ["Dernière construction", `n° ${j.build}, ${j.result == null ? "en cours" : j.result === "SUCCESS" ? "réussie" : "échouée"}`],
      ["Lancée", formatDate(j.at)],
    ] : []),
  ];
}

export const chainText = chain => chain.state === "running" ? `en cours (${doneSteps(chain)}/9 étapes)` : chain.state === "success" ? "réussie" : chain.state === "failed" ? "échouée" : "en attente";
const doneSteps = chain => STEPS.filter(([id]) => ["success", "skipped"].includes(chain.steps[id]?.state)).length;

/** The path of the measurements while the simulation runs. */
export function livePath(state) {
  const {simulator, kafka, prediction, mysql, grafana} = state.services;
  const s = simulator.figures, k = kafka.figures, m = mysql.figures;
  const node = (service, id, name, value, note) => ({id, name, state: service.state, value, note});
  return [
    node(simulator, "simulator", "Simulateur", s?.clock != null ? clock(s.clock) : null, s && (s.finished ? "scénario terminé" : s.paused ? "en pause" : "heure simulée")),
    node(kafka, "kafka", "Kafka", k?.per_minute != null ? formatNumber(k.per_minute) : null, k && "messages par minute"),
    node(prediction, "prediction", "Prédiction", on(prediction) && k ? formatNumber(k.waiting) : null, on(prediction) && k && "en attente de lecture"),
    node(mysql, "mysql", "MySQL", m?.run ? formatNumber(m.observations) : null, m?.run && "mesures enregistrées"),
    node(grafana, "grafana", "Grafana", on(grafana) ? "Courbes" : null, on(grafana) && "ouvrir le tableau de bord"),
  ].map(n => ({...n, link: n.state === "running" ? LINKS[n.id] : null}));
}

/** Tools that work, then stop: their latest result and its date. They are never shown as running. */
export function learningPath({services, results}) {
  const chain = services.airflow.figures, step = id => chain?.steps[id];
  const checks = [step("check_day"), step("check_table")].filter(Boolean);
  const failed = checks.some(c => c.state === "failed"), passed = checks.length === 2 && checks.every(c => c.state === "success");
  const r = results ?? {};
  const [driftState, driftText] = r.drift ? VERDICTS[r.drift.verdict] : ["none", null];
  const replaced = {success: "remplacé à la dernière chaîne", skipped: "gardé à la dernière chaîne"}[step("replace_model")?.state];
  const unsaved = r.version?.days != null && r.version.days !== r.days;
  const late = r.spark ? r.days - r.spark.days : 0;
  return [
    {id: "airflow", name: "Airflow", tool: "chaîne", state: !chain ? "none" : chain.state === "success" ? "success" : chain.state === "failed" ? "failed" : "starting",
      value: chain && (chain.state === "running" ? `${doneSteps(chain)}/9 étapes` : `Chaîne ${chainText(chain)}`), note: chain && formatDate(chain.ended ?? chain.started ?? new Date())},
    {id: "pandera", name: "Pandera", tool: "qualité", state: failed ? "failed" : passed ? "success" : "none",
      value: failed ? "Données refusées" : passed ? "Données correctes" : null, note: passed || failed ? formatDate(checks.at(-1).ended ?? new Date()) : null},
    {id: "evidently", name: "Evidently", tool: "dérive", state: driftState, value: driftText, note: r.drift && formatDate(r.drift.at), link: r.drift?.page},
    {id: "model", name: "Modèle", tool: "LightGBM", state: r.model ? "success" : "none", value: r.model && `Journées ${r.model.first_day} à ${r.model.last_day}`, note: r.model && (replaced ?? formatDate(r.model.at))},
    {id: "dvc", name: "DVC", tool: "versions", state: !r.version ? "none" : unsaved ? "warning" : "success",
      value: r.version && (unsaved ? "Différent de la version" : `Version ${r.version.commit}`), note: r.version && `${plural(r.version.days ?? r.days, "journée")}, ${formatDate(r.version.at)}`},
    {id: "spark", name: "Spark", tool: "historique", state: !r.spark ? "none" : late > 0 ? "warning" : "success",
      value: r.spark && `${r.spark.days} journées sur ${r.days}`, note: r.spark?.at && formatDate(r.spark.at)},
  ];
}

const LATE = 5000;               // messages: more than 3 minutes of measurements at speed x10

/** What deserves attention, the most serious first. level: problem, warning or info. */
export function alerts(state) {
  const {services, machine, docker, results} = state, found = [];
  const add = (level, text) => found.push({level, text});
  const {simulator, kafka, prediction, mysql, airflow} = services, s = simulator.figures;
  if (docker === false) add("problem", "Docker ne répond pas : Kafka, MySQL et Grafana ne peuvent pas marcher. Ouvre Docker Desktop, puis lance start_demo.bat.");
  for (const {name, state: serviceState} of serviceCards(state))
    if (serviceState === "problem") add("problem", `${name} est en marche mais ne répond pas normalement.`);
  if (on(simulator) && s) {
    // during a pause nothing is sent: the simulator only learns that Kafka is back with the next measurement
    if (s.kafka === "unreachable" && (s.kafka_waiting > 0 || !on(kafka))) add("problem", `Kafka ne reçoit plus rien. La simulation continue${s.kafka_waiting ? ` : ${plural(s.kafka_waiting, "message")} en attente dans le simulateur, ${s.kafka_waiting > 1 ? "envoyés" : "envoyé"} dès son retour` : ""}.`);
    if (s.kafka === "off") add("warning", "Le simulateur tourne sans Kafka : pas de prévision. Relance stop_demo.bat, puis start_demo.bat.");
    if (s.kafka === "ok" && prediction.state === "stopped") add("problem", `La prédiction est arrêtée.${kafka.figures ? ` ${plural(kafka.figures.waiting, "message")} en attente dans Kafka, rien n'est perdu.` : ""}`);
  }
  if (on(prediction) && mysql.state === "stopped") add("problem", "MySQL est arrêté : les prévisions attendent son retour.");
  if (on(prediction) && kafka.figures?.waiting > LATE) add("warning", `La prédiction a du retard : ${plural(kafka.figures.waiting, "message")} à lire.`);
  const chain = airflow.figures;
  const failedSteps = STEPS.filter(([id]) => chain?.steps[id]?.state === "failed" && id !== "check_drift");
  if (failedSteps.length) add("warning", `La dernière chaîne d'Airflow a échoué à l'étape « ${failedSteps[0][1]} ».`);
  if (results?.drift && results.drift.verdict !== "none") add("warning", `Evidently : ${VERDICTS[results.drift.verdict][1].toLowerCase()} sur les dernières journées.`);
  if (machine && machine.memory_free_mb < 700) add("warning", `Il ne reste que ${formatMemory(machine.memory_free_mb)} de mémoire pour les services.`);
  if (machine?.on_battery) add("warning", "Le PC est sur batterie : les calculs sont beaucoup plus lents.");
  if (results?.version?.days != null && results.version.days !== results.days)
    add("info", `Les données (${plural(results.days, "journée")}) ne sont pas celles de la dernière version DVC (${results.version.days}).`);
  if (results?.spark && results.days > results.spark.days)
    add("info", `Il manque ${plural(results.days - results.spark.days, "journée")} dans l'historique de Spark.`);
  const order = ["problem", "warning", "info"];
  return found.sort((a, b) => order.indexOf(a.level) - order.indexOf(b.level));
}

/** The sentence at the top of the page. */
export function conclusion(state, list = alerts(state)) {
  const problems = list.filter(a => a.level === "problem").length, warnings = list.filter(a => a.level === "warning").length;
  if (problems) return {level: "problem", text: plural(problems, "problème")};
  if (Object.values(state.services).some(s => s.state === "unknown")) return {level: "unknown", text: "Lecture des services…"};
  if (Object.values(state.services).some(s => s.state === "starting")) return {level: "starting", text: "Des services démarrent"};
  if (warnings) return {level: "warning", text: `${plural(warnings, "point")} à regarder`};
  const live = ["simulator", "kafka", "prediction", "mysql", "grafana"].filter(name => on(state.services[name])).length;
  const {airflow, simulator} = state.services;
  if (!on(simulator) && on(airflow) && ["running", "queued"].includes(airflow.figures?.state)) return {level: "running", text: "Un entraînement est en cours"};
  if (live === 5) return {level: "running", text: "Toute la chaîne fonctionne"};
  return on(simulator) ? {level: "running", text: "La simulation tourne seule"} : {level: "stopped", text: "La démo est arrêtée"};
}

/** The next useful thing to do, under the big buttons. link: page of this site. */
export function nextStep({services}) {
  const s = services.simulator.figures;
  if (!on(services.simulator) || !s) return {title: "Prêt à démarrer", text: "« Mode Démo » lance la simulation, les prévisions et la vue 3D."};
  if (s.finished) return {title: "Scénario terminé", text: "Relance une démonstration depuis la page Simulation.", link: "#simulation"};
  if (s.paused) return {title: "Prêt à lancer la simulation", text: "Elle attend en pause : page Simulation, bouton Reprendre.", link: "#simulation"};
  return {title: "La simulation est en route", text: `${s.scenario ?? "Simulation libre"}${s.clock != null ? `, il est ${clock(s.clock)} dans la ville` : ""}.`, link: "#simulation"};
}
