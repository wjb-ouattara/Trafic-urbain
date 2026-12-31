/** Texts shown to the user, in French. */
export const formatNumber = n => n.toLocaleString("fr-FR");
export const formatFactor = n => "×" + n.toLocaleString("fr-FR", {minimumFractionDigits: 1, maximumFractionDigits: 2});

export const formatClock = seconds =>
  [seconds / 3600 % 24, seconds / 60 % 60, seconds % 60].map(x => String(Math.floor(x)).padStart(2, "0")).join(":");

export function formatDuration(seconds) {
  const hours = Math.floor(seconds / 3600), minutes = Math.round(seconds / 60 % 60);
  return [hours && `${hours} h`, minutes && `${minutes} min`].filter(Boolean).join(" ") || "0 min";
}

export function describeState(frame) {
  if (frame.finished) return "Scénario terminé";
  if (frame.paused) return "En pause";
  const waiting = frame.accidents.some(a => a.started_at == null);
  return `Vitesse réelle ×${formatNumber(frame.actual_speed)}${waiting ? ", accident en attente de place" : ""}`;
}

export const formatError = n => n.toLocaleString("fr-FR", {minimumFractionDigits: 2, maximumFractionDigits: 2});
export const formatMemory = mb => mb < 1024 ? `${formatNumber(mb)} Mo` : `${(mb / 1024).toLocaleString("fr-FR", {minimumFractionDigits: 1, maximumFractionDigits: 1})} Go`;
export const plural = (n, word) => `${formatNumber(n)} ${word}${Math.abs(n) >= 2 ? "s" : ""}`;

/** "aujourd'hui à 02:31", "hier à 14:05", "28 déc. à 09:00" */
export function formatDate(text, now = new Date()) {
  const date = new Date(text), midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const hour = date.toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"});
  if (date >= midnight) return `aujourd'hui à ${hour}`;
  if (date >= new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)) return `hier à ${hour}`;
  return `${date.toLocaleDateString("fr-FR", {day: "numeric", month: "short"})} à ${hour}`;
}
