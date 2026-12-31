import {useId, useState} from "react";

const clock = t => new Date(t).toLocaleTimeString("fr-FR");

/** Curve of what the page has seen. points: [{t, value}]. Without `format`, a simple sparkline. */
export function Area({points, color, label, format, width = 160, height = 56, dots = false, fromZero = false}) {
  const id = useId(), [hovered, setHovered] = useState(null);
  const list = points.filter(p => p.value != null);
  if (list.length < 2) return <div className="area empty-area">{format && "La courbe se dessine…"}</div>;
  const values = list.map(p => p.value), high = Math.max(...values), low = fromZero ? 0 : Math.min(...values);
  // a steady value must look steady: noise is not blown up to the full height
  const span = Math.max(high - low, high * .25, 1), base = fromZero ? 0 : Math.max(0, (high + low - span) / 2);
  const from = list[0].t, length = Math.max(1, list.at(-1).t - from), PAD = 5;
  const x = p => PAD + (p.t - from) / length * (width - 2 * PAD), y = p => height - 6 - (p.value - base) / span * (height - 14);
  const every = Math.max(1, Math.floor(list.length / (dots ? 40 : 60)));
  const drawn = list.filter((_, i) => i % every === 0 || i === list.length - 1);
  const line = drawn.map((p, i) => `${i ? "L" : "M"}${x(p).toFixed(1)} ${y(p).toFixed(1)}`).join("");
  const marks = dots ? drawn.filter((_, i) => i % Math.ceil(drawn.length / 9) === 0 || i === drawn.length - 1) : [];
  const move = event => {
    const box = event.currentTarget.getBoundingClientRect(), at = (event.clientX - box.left) / box.width * width;
    setHovered(list.reduce((best, p) => Math.abs(x(p) - at) < Math.abs(x(best) - at) ? p : best));
  };
  return <div className="area" style={{"--series": color}}>
    <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" role="img" aria-label={label} onPointerMove={format && move} onPointerLeave={() => setHovered(null)}>
      <defs><linearGradient id={id} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={color} stopOpacity=".5" /><stop offset="1" stopColor={color} stopOpacity=".04" /></linearGradient></defs>
      <path d={`${line}L${x(drawn.at(-1)).toFixed(1)} ${height}L${x(drawn[0]).toFixed(1)} ${height}Z`} fill={`url(#${id})`} />
      <path className="area-line" d={line} />
    </svg>
    {marks.map(p => <i key={p.t} className="dot" style={{left: `${x(p) / width * 100}%`, top: `${y(p) / height * 100}%`}} />)}
    {hovered && list.includes(hovered) && <>
      <i className="dot big" style={{left: `${x(hovered) / width * 100}%`, top: `${y(hovered) / height * 100}%`}} />
      <div className="tip" style={x(hovered) > width / 2 ? {left: 6} : {right: 6}}><b>{format(hovered.value)}</b> à {clock(hovered.t)}</div>
    </>}
  </div>;
}

/** value: 0 to 1. The opening at the bottom makes a gauge of it; `full` closes the circle. */
export function Ring({value, color, children, label, full = false, className = ""}) {
  const arc = full ? 100 : 75, shown = Math.max(0, Math.min(1, value ?? 0)) * arc;
  return <div className={`ring ${className}`} role="img" aria-label={label} style={{"--series": color}}>
    <svg viewBox="0 0 120 120" aria-hidden="true"><g transform={`rotate(${full ? -90 : 135} 60 60)`}>
      <circle className="ring-track" cx="60" cy="60" r="51" pathLength="100" strokeDasharray={`${arc} 100`} />
      {shown > 0 && <circle className="ring-value" cx="60" cy="60" r="51" pathLength="100" strokeDasharray={`${shown} 100`} />}
    </g></svg>
    <div>{children}</div>
  </div>;
}
