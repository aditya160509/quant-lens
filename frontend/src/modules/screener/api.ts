import { caller, type Call } from "@/lib/request";
import { lab } from "@/modules/research/lab";

/** A request to the Screener API; a failed one throws the server's own message. */
export const send: Call = (method, path, body) => caller(lab().base)(method, path, body);
