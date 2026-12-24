import { money } from "../../leads";

export type StatFormat = "pct" | "num" | "money" | "int" | "days";
export type StatDef = { key: string; label: string; group: string; format: StatFormat; /** How it is worked out. */ how: string; /** Colour by sign. */ signed?: boolean };

const S = (group: string, rows: [string, string, StatFormat, string, boolean?][]): StatDef[] => rows.map(([key, label, format, how, signed]) => ({ key, label, group, format, how, signed }));

/** Every statistic of a run, with the definition shown on hover. All ratios use daily returns, 252 days a year and no risk-free rate. */
export const STATS: StatDef[] = [
  ...S("Return", [
    ["total_return", "Total return", "pct", "Last equity ÷ first equity − 1", true],
    ["cagr", "CAGR", "pct", "Total return as a steady yearly rate", true],
    ["excess_return", "Ahead of benchmark", "pct", "CAGR − the benchmark's CAGR", true],
    ["best_day", "Best day", "pct", "Largest daily return", true],
    ["worst_day", "Worst day", "pct", "Smallest daily return", true],
    ["best_month", "Best month", "pct", "Largest calendar-month return", true],
    ["worst_month", "Worst month", "pct", "Smallest calendar-month return", true],
    ["best_year", "Best year", "pct", "Largest calendar-year return", true],
    ["worst_year", "Worst year", "pct", "Smallest calendar-year return", true],
    ["positive_months", "Months up", "pct", "Share of calendar months above zero"],
    ["up_days", "Days up", "pct", "Share of days above zero"],
    ["best_12m", "Best 12 months", "pct", "Largest return over any 252 sessions", true],
    ["worst_12m", "Worst 12 months", "pct", "Smallest return over any 252 sessions", true],
  ]),
  ...S("Risk-adjusted", [
    ["sharpe", "Sharpe", "num", "Mean daily return ÷ its standard deviation × √252"],
    ["sortino", "Sortino", "num", "Mean daily return ÷ downside deviation × √252"],
    ["calmar", "Calmar", "num", "CAGR ÷ maximum drawdown"],
    ["omega", "Omega", "num", "Sum of gains ÷ sum of losses, daily, threshold zero"],
    ["gain_to_pain", "Gain to pain", "num", "Sum of daily returns ÷ sum of losing days"],
    ["upi", "Ulcer performance", "num", "CAGR ÷ Ulcer index"],
    ["psr", "Probabilistic Sharpe", "pct", "Chance the true Sharpe is above 1, given length, skew and tails (as in LEAN)"],
    ["treynor", "Treynor", "num", "CAGR ÷ beta"],
    ["sharpe_adjusted", "Sharpe, corrected", "num", "Sharpe with the extra spread of days that move together (Lo 2002, Newey-West)"],
    ["years_needed", "Record needed", "num", "Years of this Sharpe before it is above zero 19 times in 20"],
    ["return_on_exposure", "Return on exposure", "pct", "CAGR ÷ average share invested", true],
    ["recovery_factor", "Recovery factor", "num", "Profit ÷ largest fall, in money"],
    ["k_ratio", "K-ratio", "num", "Slope of the log account ÷ its error and length (Kestner)"],
    ["straightness", "Straightness", "num", "How closely the log account follows a straight line, 0 to 1"],
    ["m_squared", "M²", "pct", "Return a year at the benchmark's volatility", true],
    ["pain_ratio", "Pain ratio", "num", "CAGR ÷ pain index"],
    ["sterling", "Sterling", "num", "CAGR ÷ average of the five deepest falls"],
    ["burke", "Burke", "num", "CAGR ÷ root of the sum of the five deepest falls squared"],
    ["rachev", "Rachev", "num", "Average of the best 5% of days ÷ the worst 5%"],
  ]),
  ...S("Risk", [
    ["annual_vol", "Volatility", "pct", "Standard deviation of daily returns × √252"],
    ["max_drawdown", "Max drawdown", "pct", "Largest fall from a peak to a later low", true],
    ["avg_drawdown", "Average drawdown", "pct", "Mean depth of all drawdowns", true],
    ["max_drawdown_bars", "Longest drawdown", "days", "Sessions from the peak to recovery"],
    ["recovery_bars", "Recovery of the worst", "days", "Sessions from the worst low back to the peak"],
    ["longest_recovery_days", "Longest recovery", "days", "Calendar days from peak to recovery"],
    ["time_under_water", "Time under water", "pct", "Share of days below an earlier peak"],
    ["drawdowns_over_10pct", "Drawdowns over 10%", "int", "How many falls passed 10%"],
    ["pain_index", "Pain index", "pct", "Average fall from the last high"],
    ["cdar_95", "Fall, worst 5% of days", "pct", "Average distance below the last high on the worst 5% of days", true],
    ["downside_vol", "Downside volatility", "pct", "Root mean square of the losing days × √252"],
    ["max_down_days", "Losing days in a row", "int", "Longest run of days below zero"],
    ["day_payoff", "Up day over down day", "num", "Average gain on up days ÷ average loss on down days"],
    ["autocorrelation", "Day to day link", "num", "Correlation of each day's return with the day before"],
    ["exposure", "Invested", "pct", "Average share of the account in the market"],
    ["time_in_market", "Time in the market", "pct", "Share of days with a position"],
    ["ulcer", "Ulcer index", "pct", "Root mean square of the daily drawdown"],
    ["var_95", "VaR 95%", "pct", "On the worst 5% of days the loss is at least this", true],
    ["cvar_95", "CVaR 95%", "pct", "Average return of the worst 5% of days", true],
    ["var_99", "VaR 99%", "pct", "On the worst 1% of days the loss is at least this", true],
    ["cvar_99", "CVaR 99%", "pct", "Average return of the worst 1% of days", true],
    ["var_95_normal", "VaR 95%, normal", "pct", "Mean − 1.645 standard deviations", true],
    ["var_99_normal", "VaR 99%, normal", "pct", "Mean − 2.326 standard deviations", true],
    ["tail_ratio", "Tail ratio", "num", "95th percentile day ÷ size of the 5th percentile day"],
    ["skew", "Skew", "num", "Below zero: the large days are losses"],
    ["kurtosis", "Excess kurtosis", "num", "Above zero: more extreme days than a normal curve"],
  ]),
  ...S("Trades", [
    ["trades", "Trades", "int", "Closed trades"],
    ["trades_per_year", "Trades a year", "num", "Closed trades ÷ years"],
    ["win_rate", "Win rate", "pct", "Winning trades ÷ closed trades"],
    ["profit_factor", "Profit factor", "num", "Money won ÷ money lost"],
    ["payoff_ratio", "Payoff ratio", "num", "Average win ÷ average loss"],
    ["expectancy", "Expectancy", "money", "Average profit per closed trade", true],
    ["lean_expectancy", "Expectancy, LEAN", "num", "Win rate × profit-loss ratio − loss rate, on returns"],
    ["expectancy_r", "Expectancy in R", "num", "Average profit ÷ money at risk to the stop", true],
    ["profit_loss_ratio", "Profit-loss ratio, LEAN", "num", "Average winning return ÷ average losing return"],
    ["avg_return", "Average trade", "pct", "Mean return per closed trade", true],
    ["avg_win", "Average win", "money", "Mean profit of winning trades", true],
    ["avg_loss", "Average loss", "money", "Mean loss of losing trades", true],
    ["largest_win", "Largest win", "money", "Best single trade", true],
    ["largest_loss", "Largest loss", "money", "Worst single trade", true],
    ["max_consecutive_wins", "Wins in a row", "int", "Longest winning streak"],
    ["max_consecutive_losses", "Losses in a row", "int", "Longest losing streak"],
    ["avg_bars", "Time held", "days", "Mean sessions per trade"],
    ["avg_bars_win", "Winners held", "days", "Mean sessions per winning trade"],
    ["avg_bars_loss", "Losers held", "days", "Mean sessions per losing trade"],
    ["edge_ratio", "Edge ratio", "num", "Mean best excursion ÷ mean worst excursion"],
    ["sqn", "System quality", "num", "√trades × mean return ÷ its standard deviation"],
    ["kelly", "Kelly fraction", "pct", "Win rate − loss rate ÷ payoff ratio"],
    ["days_between_trades", "Days between trades", "days", "Sessions ÷ closed trades"],
    ["outlier_trades", "Outlier trades", "int", "Trades beyond three standard deviations of the profit"],
    ["profit_without_outliers", "Profit without outliers", "money", "Closed profit less the outlier trades", true],
    ["winning_trades_needed", "Winners that carry it", "num", "How many equal winners would share the gains as unevenly"],
    ["turnover", "Turnover", "num", "Money traded a year ÷ average account"],
    ["fees_total", "Costs paid", "money", "Commission, slippage and borrow"],
    ["volume_traded", "Volume traded", "money", "Value of every buy and sell"],
  ]),
  ...S("Against the benchmark", [
    ["alpha", "Alpha", "pct", "Yearly return left after beta × the benchmark", true],
    ["jensen_alpha", "Jensen's alpha", "pct", "CAGR − beta × the benchmark's CAGR (as in LEAN)", true],
    ["beta", "Beta", "num", "Covariance with the benchmark ÷ its variance"],
    ["correlation", "Correlation", "num", "Daily returns against the benchmark's"],
    ["r_squared", "R²", "num", "Share of daily moves the benchmark explains"],
    ["information_ratio", "Information ratio", "num", "Yearly return ahead ÷ tracking error"],
    ["tracking_error", "Tracking error", "pct", "Volatility of the daily difference × √252"],
    ["months_ahead", "Months ahead", "pct", "Share of months above the benchmark"],
    ["up_capture", "Up capture", "pct", "Mean return on the benchmark's up days ÷ its own"],
    ["down_capture", "Down capture", "pct", "Mean return on the benchmark's down days ÷ its own"],
    ["benchmark_total_return", "Benchmark return", "pct", "Total return of the benchmark", true],
    ["benchmark_cagr", "Benchmark CAGR", "pct", "Yearly return of the benchmark", true],
    ["benchmark_max_drawdown", "Benchmark drawdown", "pct", "The benchmark's largest fall", true],
    ["benchmark_sharpe", "Benchmark Sharpe", "num", "Sharpe of the benchmark"],
  ]),
];
export const STAT = Object.fromEntries(STATS.map((s) => [s.key, s])) as Record<string, StatDef>;
export const GROUPS = [...new Set(STATS.map((s) => s.group))];
export const DEFAULT_STATS = ["total_return", "cagr", "sharpe", "max_drawdown", "win_rate", "profit_factor", "trades", "fees_total"];
export const MAX_STATS = 12;

export function formatStat(d: StatDef, v: number | null | undefined): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return "–";
  if (d.format === "pct") return `${(v * 100).toFixed(Math.abs(v) >= 1 ? 0 : 1)}%`;
  if (d.format === "money") return Math.abs(v) < 1e5 ? `${v < 0 ? "-" : ""}$${Math.abs(Math.round(v)).toLocaleString("en-US")}` : money(v);
  if (d.format === "int") return Math.round(v).toLocaleString("en-US");
  if (d.format === "days") return `${v.toFixed(v < 10 ? 1 : 0)}d`;
  return v.toFixed(2);
}
export const toneOf = (d: StatDef, v: number | null | undefined) => (d.signed && typeof v === "number" && v !== 0 ? (v > 0 ? "up" : "down") : null);

const KEY = "studio:stats";
/** A statistic of the reader's own: a formula over the others, picked under this key. */
export type OwnStat = { name: string; expr: string };
export const ownKey = (name: string) => `own:${name}`;
const known = (k: unknown): k is string => typeof k === "string" && (k in STAT || k.startsWith("own:"));
export const savedStats = (): string[] => { try { const v = JSON.parse(localStorage.getItem(KEY) ?? "null") as unknown; return Array.isArray(v) && v.some(known) ? v.filter(known).slice(0, MAX_STATS) : DEFAULT_STATS; } catch { return DEFAULT_STATS; } };
export const saveStats = (keys: string[]) => { try { localStorage.setItem(KEY, JSON.stringify(keys)); } catch { /* storage blocked */ } };
