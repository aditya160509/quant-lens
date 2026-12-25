import type { Answer, Job } from "./job.ts";

/** Runs jobs in workers, a few at a time. Each lane has its own worker, so a slow script never holds the others up, and one that never ends is stopped with its worker. */

type Waiting = { id: number; job: Job; done: (a: Answer) => void };
class Lane {
  private w: Worker | null = null; private queue: Waiting[] = []; private now: Waiting | null = null; private n = 0; private clock: ReturnType<typeof setTimeout> | undefined;
  get load() { return this.queue.length + (this.now ? 1 : 0); }
  run(job: Job) { return new Promise<Answer>((done) => { this.queue.push({ id: ++this.n, job, done }); this.next(); }); }
  private next() {
    if (this.now || !this.queue.length) return; this.now = this.queue.shift()!;
    if (!this.w) { this.w = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" }); this.w.onmessage = (e: MessageEvent<{ id: number; answer: Answer }>) => { if (e.data.id === this.now?.id) this.end(e.data.answer); }; this.w.onerror = (e) => { this.stop(); this.end({ ok: false, error: { message: e.message || "The script could not be run", line: 1, col: 1, end: 1 } }); }; }
    this.clock = setTimeout(() => { this.stop(); this.end({ ok: false, error: { message: "The script took too long and was stopped", line: 1, col: 1, end: 1 } }); }, (this.now.job.budget ?? 20000) + 8000);
    this.w.postMessage({ id: this.now.id, job: this.now.job });
  }
  private end(a: Answer) { clearTimeout(this.clock); const d = this.now; this.now = null; d?.done(a); this.next(); }
  private stop() { this.w?.terminate(); this.w = null; }
}
const lanes = Array.from({ length: typeof navigator === "undefined" ? 1 : Math.max(2, Math.min(4, (navigator.hardwareConcurrency || 4) - 1)) }, () => new Lane());

export type Fetches = { bars: (symbol: string, tf: string, job: Job) => Promise<Job["series"][string]>; figure: (symbol: string, what: string) => Promise<Job["figures"][string]>; library: (path: string) => Promise<string> };
/** A job run to its end: whatever the script asks for on the way is fetched and the script is run again with it. */
export async function runJob(job: Job, get: Fetches): Promise<Answer> {
  const lane = lanes.reduce((a, b) => (b.load < a.load ? b : a)); let j = job;
  for (let i = 0; i < 60; i++) {
    const a = await lane.run(j); if (a.ok === true || !a.need) return a; const { kind, symbol, what } = a.need;
    if (kind === "library") j = { ...j, libraries: { ...j.libraries, [symbol]: await get.library(symbol).catch(() => "") } };
    else if (kind === "figure") j = { ...j, figures: { ...j.figures, [`${symbol}|${what}`]: await get.figure(symbol, what).catch(() => null) } };
    else j = { ...j, series: { ...j.series, [`${symbol}|${what}`]: await get.bars(symbol, what, j).catch(() => null) } };
  }
  return { ok: false, error: { message: "The script asks for more than 60 other series", line: 1, col: 1, end: 1 } };
}
