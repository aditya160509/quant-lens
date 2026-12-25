import labs from "./labs";
import averages from "./averages";
import oscillators from "./oscillators";
import patterns from "./patterns";
import strategies from "./strategies";
import structure from "./structure";
import volume from "./volume";

export type Item = { name: string; group: string; source: string; about?: string };
export const read = (text: string): Item[] => text.split(/^=== /m).slice(1).map((x) => { const i = x.indexOf("\n"), [name, group] = x.slice(0, i).split(" | "); return { name: name!, group: group!.trim(), source: x.slice(i + 1).trimEnd() }; });
/** Company figures: each a line that steps on the day it became known. */
const FIGURES: [string, string, string, string][] = [["Income statement", "TOTAL_REVENUE", "Revenue", "volume"], ["Income statement", "GROSS_PROFIT", "Gross Profit", "volume"], ["Income statement", "OPER_INCOME", "Operating Income", "volume"], ["Income statement", "NET_INCOME", "Net Income", "volume"], ["Income statement", "EARNINGS_PER_SHARE", "Earnings Per Share", "price"], ["Balance sheet", "TOTAL_ASSETS", "Total Assets", "volume"], ["Balance sheet", "TOTAL_LIABILITIES", "Total Liabilities", "volume"], ["Balance sheet", "TOTAL_EQUITY", "Total Equity", "volume"], ["Balance sheet", "CASH_N_SHORT_TERM_INVEST", "Cash", "volume"], ["Balance sheet", "TOTAL_DEBT", "Total Debt", "volume"], ["Balance sheet", "TOTAL_SHARES_OUTSTANDING", "Shares", "volume"], ["Cash flow", "CASH_F_OPERATING_ACTIVITIES", "Operating Cash Flow", "volume"], ["Ratios", "GROSS_MARGIN", "Gross Margin", "price"], ["Ratios", "OPERATING_MARGIN", "Operating Margin", "price"], ["Ratios", "NET_MARGIN", "Net Margin", "price"], ["Ratios", "RETURN_ON_EQUITY", "Return on Equity", "price"], ["Ratios", "RETURN_ON_ASSETS", "Return on Assets", "price"], ["Ratios", "DEBT_TO_EQUITY", "Debt to Equity", "price"], ["Ratios", "PRICE_EARNINGS", "Price to Earnings", "price"], ["Ratios", "PRICE_SALES", "Price to Sales", "price"], ["Ratios", "PRICE_BOOK", "Price to Book", "price"]];
export const COMPANY: Item[] = FIGURES.map(([group, id, name, format]) => ({ group, name, source: `//@version=6\nindicator("${name}", format = format.${format})\nv = request.financial(syminfo.tickerid, "${id}", "TTM")\nplot(v, "${name}", #2962ff, 2, plot.style_stepline)` }));
export const SCRIPTS: Item[] = [averages, oscillators, volume, structure, patterns].flatMap(read);
export const STRATEGIES: Item[] = read(strategies);
/** What our other labs know, drawn on the chart. */
export const LABS: Item[] = read(labs);
export const EVERYTHING = [...SCRIPTS, ...LABS, ...STRATEGIES, ...COMPANY];
