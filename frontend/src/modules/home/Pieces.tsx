import Link from "next/link";
import { ArrowRight } from "@/kit/icons";
import build from "./img/app/buildpart.webp";
import factor from "./img/app/factorpart.webp";
import risk from "./img/app/riskpart.webp";
import stress from "./img/app/stresspart.webp";
import { Lens } from "./Lens";

const PARTS = [
  { ask: "What could sink me?", to: "/portfolio/risk", lab: "Portfolio", src: risk, at: [0.4, 0.41], alt: "Money and risk of each holding: NVDA is 8% of the money and 21% of the risk", wide: true },
  { ask: "What if it crashes?", to: "/portfolio/stress", lab: "Stress", src: stress, at: [0.17, 0.62], alt: "The portfolio day by day through the Covid crash, against SPY", wide: false },
  { ask: "Can I build it?", to: "/studio/build", lab: "Studio", src: build, at: [0.57, 0.27], alt: "The strategy builder, with blocks on the left and strategies to start from on the right", wide: false },
  { ask: "Does it still work?", to: "/factors/factor", lab: "Factors", src: factor, at: [0.63, 0.5], alt: "The growth of momentum since 1927, with the year it was published", wide: true },
] as const;

/** Four questions, each answered by the page of the app that answers it. */
export function Pieces() {
  return (
    <div className="hm-asks">
      {PARTS.map((p) => (
        <article key={p.ask} data-wide={p.wide || undefined}>
          <h3>{p.ask}</h3>
          <Link href={p.to} className="go">{p.lab}<ArrowRight size={15} aria-hidden /></Link>
          <Lens src={p.src} alt={p.alt} at={p.at as unknown as [number, number]} sizes={p.wide ? "(max-width: 1000px) 100vw, 1100px" : "(max-width: 1000px) 100vw, 820px"} />
        </article>
      ))}
    </div>
  );
}
