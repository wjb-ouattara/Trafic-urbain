/**
 * What the user has chosen but not applied yet, compared with what the server runs.
 * draft: {scenario?, seed?}, only the fields that were touched. scenario: id of a file, or null for the free simulation.
 */
export const FREE = {id: null, name: null, seed: 42, description: "Demande constante, sans fin ni événement prévu"};

/** The running scenario among those of the list; undefined when the server was started with another file. */
export const findRunning = (frame, scenarios) =>
  frame.scenario == null ? FREE : scenarios.find(s => s.id === frame.scenario_id);

export function resolveChoice(draft, frame, scenarios) {
  const running = findRunning(frame, scenarios);
  const chosen = "scenario" in draft ? [FREE, ...scenarios].find(s => s.id === draft.scenario) : running;
  const seed = "seed" in draft ? draft.seed : "scenario" in draft ? chosen?.seed : frame.seed;
  const validSeed = Number.isInteger(seed) && seed >= 0 && seed < 2 ** 31;
  const changed = chosen !== running || seed !== frame.seed;
  return {chosen, seed, validSeed, changed};
}

/** Only what was changed: a scenario started from another file can be restarted without being in the list. */
export function restartCommand(draft, choice) {
  const command = {action: "restart"};
  if ("scenario" in draft) command.scenario = draft.scenario;
  if ("scenario" in draft || "seed" in draft) command.seed = choice.seed;
  return command;
}
