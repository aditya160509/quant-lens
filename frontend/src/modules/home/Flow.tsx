import { CandlestickChart, Database, FileText, FlaskConical, Layers, ListFilter, PieChart, BrainCircuit, Waves, Upload, type LucideIcon } from "@/kit/icons";
import { Mark } from "@/workspace/Mark";
import { MARKS } from "./marks";

const IN: [LucideIcon, string][] = [[CandlestickChart, "Prices"], [FileText, "Published factors"], [Database, "Rates and economy"], [Upload, "Your files"]];
const LABS: [LucideIcon, string][] = [[ListFilter, "Screener"], [Layers, "Factors"], [FlaskConical, "Research"], [Waves, "Volatility"], [BrainCircuit, "ML"], [CandlestickChart, "Studio"]];
const inY = (i: number) => 64 + i * 104, labY = (i: number) => 40 + i * 70, MID = 220;
const bend = (x0: number, y0: number, x1: number, y1: number, turn: number) => { const d = Math.sign(y1 - y0), r = Math.min(14, Math.abs(y1 - y0) / 2); return d ? `M${x0} ${y0}H${turn - r}Q${turn} ${y0} ${turn} ${y0 + d * r}V${y1 - d * r}Q${turn} ${y1} ${turn + r} ${y1}H${x1}` : `M${x0} ${y0}H${x1}`; };
const WIRES = [...IN.map((_, i) => bend(236, inY(i), 414, MID, 330)), ...LABS.map((_, i) => bend(538, MID, 716, labY(i), 624)), ...LABS.map((_, i) => bend(908, labY(i), 1072, MID, 990))];

/** What goes in, what works on it, and what comes out. Light travels the wires. */
export function Flow() {
  return (
    <div className="hm-flow" role="img" aria-label="Prices, published factors, rates and your own files go into ATLAS. Six labs work on them. Your portfolio comes out.">
      <svg viewBox="0 0 1320 440" aria-hidden>
        {WIRES.map((d, i) => <path key={i} d={d} />)}{WIRES.map((d, i) => <path key={`l${i}`} d={d} pathLength={100} className="light" style={{ animationDelay: `${(i < 4 ? i * 0.5 : i < 10 ? 2.4 + (i - 4) * 0.35 : 5 + (i - 10) * 0.35).toFixed(2)}s` }} />)}
        {IN.map((_, i) => <circle key={i} cx={236} cy={inY(i)} r={4} />)}{LABS.map((_, i) => <g key={i}><circle cx={716} cy={labY(i)} r={4} /><circle cx={908} cy={labY(i)} r={4} /></g>)}<circle cx={1072} cy={MID} r={4} />
      </svg>
      {IN.map(([I, name], i) => <span key={name} className="node" style={{ left: 0, top: inY(i) - 28, width: 236 }}><I size={18} />{name}</span>)}
      <span className="core"><Mark /></span>
      {LABS.map(([I, name], i) => <span key={name} className="node" style={{ left: 716, top: labY(i) - 24, width: 192, height: 48 }}><I size={18} />{name}</span>)}
      <span className="node out" style={{ left: 1072, top: MID - 52, width: 248, height: 104 }}><PieChart size={22} /><span>Your portfolio<i>{(["nvidia", "apple"] as const).map((k) => <svg key={k} viewBox="0 0 24 24"><path d={MARKS[k]} /></svg>)}</i></span></span>
    </div>
  );
}
