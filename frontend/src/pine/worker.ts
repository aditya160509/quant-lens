import { type Job, work } from "./job.ts";

self.onmessage = (e: MessageEvent<{ id: number; job: Job }>) => { (self as unknown as { postMessage: (m: unknown) => void }).postMessage({ id: e.data.id, answer: work(e.data.job) }); };
