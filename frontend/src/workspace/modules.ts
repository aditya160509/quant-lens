import { BrainCircuit, CandlestickChart, FlaskConical, Layers, ListFilter, PieChart, Waves, type LucideIcon } from "@/kit/icons";

export type ModuleLink = { id: string; label: string; href: string; icon: LucideIcon; blurb: string; pages?: { label: string; href: string }[] };

/** Workspace modules and their pages; drives the top-bar menus on every page. */
export const MODULES: ModuleLink[] = [
  { id: "screener", blurb: "Find and rank names", label: "Screener", href: "/screener", icon: ListFilter, pages: [
    { label: "Overview", href: "/screener" },
    { label: "Screen", href: "/screener/screen" }, { label: "Rank", href: "/screener/composite" }, { label: "Test", href: "/screener/backtest" },
    { label: "Monitor", href: "/screener/alerts" }, { label: "Saved", href: "/screener/saved" }, { label: "More", href: "/screener/more" }] },
  { id: "studio", blurb: "Write, test and run strategies", label: "Studio", href: "/studio", icon: CandlestickChart, pages: [
    { label: "Home", href: "/studio" },
    { label: "Chart", href: "/studio/chart" }, { label: "Build", href: "/studio/build" }, { label: "Backtest", href: "/studio/backtest" }, { label: "Optimise", href: "/studio/optimise" },
    { label: "Validate", href: "/studio/validate" }, { label: "Runs", href: "/studio/runs" }, { label: "Projects", href: "/studio/projects" }, { label: "Agents", href: "/studio/agents" }, { label: "Live", href: "/studio/live" }, { label: "Data", href: "/studio/data" }] },
  { id: "portfolio", blurb: "What you own, its risk and what to change", label: "Portfolio", href: "/portfolio", icon: PieChart, pages: [
    { label: "Overview", href: "/portfolio" },
    { label: "Performance", href: "/portfolio/performance" }, { label: "Risk", href: "/portfolio/risk" }, { label: "Stress", href: "/portfolio/stress" },
    { label: "Construct", href: "/portfolio/construct" }, { label: "Backtest", href: "/portfolio/backtest" }, { label: "Plan", href: "/portfolio/plan" }, { label: "Rebalance", href: "/portfolio/rebalance" }] },
  { id: "factors", blurb: "What moves returns, and what still works", label: "Factors", href: "/factors", icon: Layers, pages: [
    { label: "Overview", href: "/factors" }, { label: "Library", href: "/factors/library" }, { label: "Factor", href: "/factors/factor" }, { label: "Test", href: "/factors/test" },
    { label: "Exposure", href: "/factors/exposure" }, { label: "Risk model", href: "/factors/risk" }, { label: "Combine", href: "/factors/combine" }, { label: "Hidden factors", href: "/factors/hidden" }] },
  { id: "volatility", blurb: "How much things move, and how much they will", label: "Volatility", href: "/volatility", icon: Waves, pages: [
    { label: "Overview", href: "/volatility" }, { label: "Screen", href: "/volatility/screen" }, { label: "Name", href: "/volatility/name" }, { label: "Forecast", href: "/volatility/forecast" },
    { label: "Options", href: "/volatility/options" }, { label: "Events", href: "/volatility/events" }, { label: "Together", href: "/volatility/together" }, { label: "Size", href: "/volatility/size" }] },
  { id: "ml", blurb: "Models, risk and allocation", label: "ML", href: "/ml", icon: BrainCircuit, pages: [
    { label: "Overview", href: "/ml" },
    { label: "Validate", href: "/ml/validate" }, { label: "Alpha", href: "/ml/alpha" }, { label: "Volatility & risk", href: "/ml/volatility" },
    { label: "Allocation", href: "/ml/allocation" }, { label: "Strategy studio", href: "/ml/studio" }] },
  { id: "research", blurb: "From a question to a finished paper", label: "Research", href: "/research", icon: FlaskConical, pages: [
    { label: "Home", href: "/research" }, { label: "Library", href: "/research/library" }, { label: "Data", href: "/research/data" }, { label: "Notebook", href: "/research/notebook" }, { label: "Regression", href: "/research/regression" }, { label: "Survey", href: "/research/survey" },
    { label: "Events", href: "/research/events" }, { label: "Causal", href: "/research/causal" }, { label: "Time series", href: "/research/timeseries" }, { label: "Signals", href: "/research/signals" }, { label: "Paper", href: "/research/paper" }] },
];
