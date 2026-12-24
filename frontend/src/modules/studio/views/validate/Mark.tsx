import { Check, CircleAlert, Minus, X } from "@/kit/icons";
import type { State, Status } from "./shared";

export function Mark({ status }: { status: Status | State }) {
  const s = status === "yes" ? "pass" : status === "no" ? "fail" : status === "maybe" ? "warn" : status === "none" ? "skipped" : status;
  const [Icon, label] = { pass: [Check, "Pass"], warn: [CircleAlert, "Close"], fail: [X, "Fail"], skipped: [Minus, "Not run"] }[s] as [typeof Check, string];
  return <span className="va-mark" data-s={s} role="img" aria-label={label} title={label}><Icon size={13} /></span>;
}
