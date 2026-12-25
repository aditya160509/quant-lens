import Link from "next/link";
import { ArrowRight, Blend, ChevronDown, Code2, Gauge, GitCompare, History, MoreHorizontal, PieChart, Plus, Save, Scale, Search, ShieldCheck, SlidersHorizontal, TrendingUp, Waves, Pencil } from "@/kit/icons";
import { MARKS } from "./marks";

const Pointer = ({ className }: { className?: string }) => <svg className={`cursor ${className ?? ""}`} viewBox="0 0 24 24" aria-hidden><path d="M5 2.5 19.5 14l-6.6.9L9.4 21z" /></svg>;
const Go = ({ to, label }: { to: string; label: string }) => <Link href={to} className="go" aria-label={label}><ArrowRight size={16} /></Link>;

/** Parts of the app at work, lit where the eye should go and lost in the dark elsewhere. */
export function Pieces() {
  return (
    <>
      <div className="hm-pair">
        <article>
          <div className="art book" aria-hidden>
            <div className="sheet">
              <aside><header>Core<span><SlidersHorizontal size={15} /><Search size={15} /></span></header>{([[PieChart, "Overview"], [TrendingUp, "Performance"], [Gauge, "Risk"], [History, "Stress"], [Blend, "Construct"], [GitCompare, "Backtest"], [SlidersHorizontal, "Plan"], [Scale, "Rebalance"]] as const).map(([I, n], i) => <span key={n} data-on={i === 2 || undefined}><I size={16} />{n}</span>)}</aside>
              <div><header><svg viewBox="0 0 24 24" className="nv"><path d={MARKS.nvidia} /></svg>NVIDIA<MoreHorizontal size={17} /></header><p>8% of the money.<br /><b>21% of the risk.</b></p></div>
            </div>
            <div className="menu"><span><History size={16} />Stress test it</span><span><Blend size={16} />Build a new mix</span><span data-on><SlidersHorizontal size={16} />Plan a change</span><span><GitCompare size={16} />Backtest it</span><span><Scale size={16} />Rebalance</span><Pointer /></div>
          </div>
          <p><b>Portfolio.</b> Find the one holding that carries the risk.</p><Go to="/portfolio/risk" label="Open Portfolio" />
        </article>
        <article>
          <div className="art talk" aria-hidden>
            <p>Load a published anomaly, or write your own.</p>
            <pre><i>1</i>  <u>rank</u>(<br /><i>2</i>    <u>delay</u>(close, <s>1</s>) / <u>delay</u>(close, <s>12</s>)<br /><i>3</i>    - <s>1</s><br /><i>4</i>  )</pre>
            <p className="q">Would a fake version look just as good?</p>
            <div className="type">Test this signal…<Plus size={16} /></div>
          </div>
          <p><b>Research.</b> The questions a referee would ask.</p><Go to="/research" label="Open Research" />
        </article>
      </div>
      <div className="hm-two">
        <article>
          <h3>Write it your way</h3><Link href="/studio" className="line">Open Studio</Link>
          <div className="art write" aria-hidden>
            <pre><b>class</b> <u>Strategy</u>:{"\n"}    <b>def</b> <u>on_bar</u>(self, ctx):{"\n"}        <b>if</b> ctx.position &lt;= <s>0</s> <b>and</b>{"\n"}           ctx.rule(<em>"rank(roc(close, 252)) &gt; 0.9"</em>):{"\n"}            ctx.<u>buy</u>(){"\n"}        <b>elif</b> ctx.rule(<em>"rank(…) &lt; 0.7"</em>):{"\n"}            ctx.<u>sell</u>()</pre>
            <div className="menu one"><span><Save size={16} />Save<kbd>⌘ S</kbd></span><span><History size={16} />Versions</span><span><ShieldCheck size={16} />Tests</span><span data-on><Plus size={16} />New strategy</span></div>
            <div className="menu two"><span><Pencil size={16} />English</span><span data-on><SlidersHorizontal size={16} />Blocks</span><span><Code2 size={16} />Formula</span><span><svg viewBox="0 0 24 24" className="py"><path d={MARKS.python} /></svg>Python</span><Pointer /></div>
          </div>
        </article>
        <article>
          <h3>Old ideas fade</h3><Link href="/factors" className="line">Open Factors</Link>
          <div className="art fade" aria-hidden>
            {([["Quality minus junk", "2019", "4.1%", "−0.3%"], ["Value", "1993", "4.7%", "2.1%"], ["Momentum", "1997", "9.3%", "4.7%"]] as const).map(([n, yr, was, is]) => <div key={n}><span className="tile"><Waves size={17} /></span><b>{n}</b><span>Published {yr}</span><p><s>{was}</s><ArrowRight size={15} /><strong>{is}</strong><small>a year since</small></p></div>)}
            <span className="pick">Published factors<ChevronDown size={13} /></span>
          </div>
        </article>
      </div>
    </>
  );
}
