import { BookOpen, CalendarDays, ChartLine, ClipboardCheck, Database, FileText, GitFork, Home, NotebookPen, Radio, Sigma, type LucideIcon } from "@/kit/icons";
import type { PageId } from "./api";

export type Page = { id: PageId; label: string; icon: LucideIcon; ask: string; first?: boolean };

/** The menu, in three groups: work, study, write. */
export const PAGES: Page[] = [
  { id: "home", label: "Home", icon: Home, ask: "What am I working on, and what is next?" },
  { id: "library", label: "Library", icon: BookOpen, ask: "What is known, and what did I think of it?" },
  { id: "data", label: "Data", icon: Database, ask: "Is my data right, and what can it answer?" },
  { id: "notebook", label: "Notebook", icon: NotebookPen, ask: "Can I just try something?" },
  { id: "regression", label: "Regression", icon: Sigma, ask: "Is X related to Y?", first: true },
  { id: "survey", label: "Survey", icon: ClipboardCheck, ask: "What did my own respondents say?" },
  { id: "events", label: "Events", icon: CalendarDays, ask: "What happened around this date?" },
  { id: "causal", label: "Causal", icon: GitFork, ask: "Did this cause that?" },
  { id: "timeseries", label: "Time series", icon: ChartLine, ask: "Does this move or predict that, over time?" },
  { id: "signals", label: "Signals", icon: Radio, ask: "Does this predict returns, and is it new?" },
  { id: "paper", label: "Paper", icon: FileText, ask: "Can I finish this, and can someone check it?", first: true },
];
export const STUDY_PAGES: PageId[] = ["regression", "survey", "events", "causal", "timeseries", "signals"];
export const hrefOf = (id: PageId, rest = "") => (id === "home" ? "/research" : `/research/${id}`) + rest;
