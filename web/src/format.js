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
