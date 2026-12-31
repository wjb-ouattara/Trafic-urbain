import {LOGOS} from "./logos.js";

const LINES = {
  home: "M3 11 12 3l9 8M5.5 9.5V21h4.5v-6h4v6h4.5V9.5",
  services: "M4 4h16v6H4zM4 14h16v6H4zM7.5 7h.01M7.5 17h.01M11 7h6M11 17h6",
  simulation: "M5 17H3.5v-4l2-5.5h13l2 5.5v4H19M9 17h6M4 13h16M7 19.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4M17 19.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4",
  flow: "M5 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M19 14.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M5 21.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M7.5 5c5 0 4 7 9 7M7.5 19c5 0 4-7 9-7",
  events: "M6 2.5h9l4 4v15H6zM14.5 2.5V7H19M9 11h7M9 14.5h7M9 18h4",
  pulse: "M1 13h5l2.5-7 4 14 3.5-11 2 4h5",
  check: "M5 12.5 10 17.5 19.5 7",
  cpu: "M6 6h12v12H6zM9.5 9.5h5v5h-5zM9 6V2.5M12 6V2.5M15 6V2.5M9 21.5V18M12 21.5V18M15 21.5V18M6 9H2.5M6 12H2.5M6 15H2.5M21.5 9H18M21.5 12H18M21.5 15H18",
  data: "M4 5.5C4 1.8 20 1.8 20 5.5S4 9.2 4 5.5V18.5C4 22.2 20 22.2 20 18.5V5.5M4 12c0 3.7 16 3.7 16 0",
  bell: "M12 3a6 6 0 0 0-6 6v5l-2 3.5h16L18 14V9a6 6 0 0 0-6-6M10 20.5h4",
  cube: "M12 2.5 20.5 7v10L12 21.5 3.5 17V7zM3.5 7l8.5 4.5L20.5 7M12 11.5v10",
  shield: "M12 2.5 20 5.5v6c0 5-3.5 8.3-8 10-4.5-1.7-8-5-8-10v-6zM8.5 12l2.5 2.5 4.5-5",
  rocket: "M9 15 5 11l3-4 4-.5C15 3 18 2.5 21.5 2.5 21.5 6 21 9 17.5 12l-.5 4-4 3zM15 9h.01M6 15c-2 .5-3 3-3 6 3 0 5.5-1 6-3",
  bars: "M4 20.5v-8M9.3 20.5v-13M14.7 20.5v-10M20 20.5v-17",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M12 7v5.2l3.5 2",
  refresh: "M20 11a8 8 0 0 0-14.5-3.5L3.5 10M3.5 4.5V10H9M4 13a8 8 0 0 0 14.5 3.5l2-2.5M20.5 19.5V14H15",
  play: "M7 4.5v15l12.5-7.5z",
  stop: "M6 6h12v12H6z",
  learn: "M12 5 1.5 10 12 15l10.5-5zM5.5 12v5c3.5 3 9.5 3 13 0v-5M22.5 10v6",
  view: "M12 2.5 20.5 7v10L12 21.5 3.5 17V7zM8 14.5l4 2.3 4-2.3M8 11l4 2.3L16 11M8 7.7 12 5.5l4 2.2",
  more: "M12 5.5h.01M12 12h.01M12 18.5h.01",
  arrow: "M4 12h16M14 6l6 6-6 6",
  info: "M12 11v6M12 7.2h.01",
  model: "M12 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M6 21.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M18 21.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M12 7.5V12M12 12l-5 4.7M12 12l5 4.7",
  quality: "M9 4H5v17.5h14V4h-4M9 2.5h6v3.5H9zM8.5 13.5l2.5 2.5 4.5-5",
  drift: "M3 18c4 0 4-9 7-9s3 6 5 6 2.5-9 6-9M3 21.5h18",
  forecast: "M3 17l5-6 4 3 3-4M15 10l6-6M16.5 4H21v4.5",
};

export const Icon = ({name, size = 20, solid = false}) => <svg className="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"
  fill={solid ? "currentColor" : "none"} stroke="currentColor" strokeWidth={name === "more" ? 3 : 1.9} strokeLinecap="round" strokeLinejoin="round"><path d={LINES[name]} /></svg>;

// parts of the project that have no logo of their own
const OWN = {simulator: ["simulation", "#35d0a5"], prediction: ["forecast", "#a78bfa"], model: ["model", "#a78bfa"], pandera: ["quality", "#4aa8ff"], evidently: ["drift", "#ff7f8a"]};

export function Logo({id, size = 28}) {
  if (LOGOS[id]) return <svg className="logo" width={size} height={size} viewBox={LOGOS[id].box ?? "0 0 24 24"} fill={LOGOS[id].color} stroke={LOGOS[id].color} strokeWidth={LOGOS[id].thicker ?? 0} aria-hidden="true"><path d={LOGOS[id].path} /></svg>;
  const [name, color] = OWN[id];
  return <span className="logo" style={{color}}><Icon name={name} size={size} /></span>;
}

/** Twin Center, its neighbours and a car. */
export const Skyline = () => <svg className="skyline" viewBox="0 0 170 92" aria-hidden="true">
  <defs><linearGradient id="tower" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#4db5ff" /><stop offset="1" stopColor="#0b4fd6" /></linearGradient></defs>
  <g fill="url(#tower)">
    <path d="M66 14l7-5 7 5v62H66zM84 6l7-5 7 5v70H84z" />
    <path opacity=".8" d="M20 48h10v28H20zM32 38h11v38H32zM46 30h8v46h-8zM56 42h8v34h-8zM101 34h10v42h-10zM113 26h9v50h-9zM125 42h11v34h-11zM138 52h9v24h-9z" />
  </g>
  <path stroke="#06122e" strokeWidth="1.5" strokeDasharray="2 3" d="M69.5 20v50M73 18v52M76.5 20v50M87.5 13v57M91 11v59M94.5 13v57M35.5 44v28M39.5 44v28M50 36v36M104.5 40v32M108 40v32M117.5 32v40M128.5 48v24M132.5 48v24M24 54v18" />
  <path fill="#06122e" stroke="#7fd0ff" strokeWidth="2" strokeLinejoin="round" d="M44 80c0-7 2-9 12-10l10-8c3-2 24-2 28 0l11 8c14 1 18 3 18 10z" />
  <path fill="none" stroke="#7fd0ff" strokeWidth="1.6" d="M64 70h36M81 62v8" />
  <g fill="#06122e" stroke="#7fd0ff" strokeWidth="2"><circle cx="61" cy="80" r="5.5" /><circle cx="107" cy="80" r="5.5" /></g>
  <path stroke="#1e78ff" strokeWidth="1.6" strokeLinecap="round" d="M6 87.5h158" />
</svg>;
