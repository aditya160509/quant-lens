import Link from "next/link";

export default function ResearchPage() {
  return (
    <div className="island" style={{ height: "100%", display: "grid", placeContent: "center", justifyItems: "center", gap: 14, padding: 24, textAlign: "center" }}>
      <h1 style={{ fontSize: 22, fontWeight: 600, letterSpacing: "-0.025em" }}>Research is being rebuilt</h1>
      <Link className="btn" href="/factors/test">Test a factor</Link>
    </div>
  );
}
