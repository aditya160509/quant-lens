export type Call = <T>(method: string, path: string, body?: unknown, signal?: AbortSignal) => Promise<T>;

/** A request that answers, or throws the server's own message with its `status` and `detail`. */
export async function request(url: string, method: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  const form = body instanceof FormData;
  const ask = () => fetch(url, { method, signal, headers: body === undefined || form ? undefined : { "Content-Type": "application/json" }, body: body === undefined ? undefined : form ? body : JSON.stringify(body) });
  let res = await ask();
  // Turned away for asking too fast (429) means nothing was done, so the same question can wait its turn instead of showing an error on a card.
  for (const wait of [1000, 3000, 6000, 12_000]) { if (res.status !== 429 || signal?.aborted) break; await new Promise((ok) => setTimeout(ok, wait)); res = await ask(); }
  if (res.ok) return res;
  const detail = ((await res.json().catch(() => null)) as { detail?: unknown } | null)?.detail, d = (Array.isArray(detail) ? detail[0] : detail) as { reason?: string; message?: string; msg?: string } | undefined;
  throw Object.assign(new Error(typeof detail === "string" ? detail : d?.reason ?? d?.message ?? d?.msg ?? `Request failed (${res.status})`), { status: res.status, detail });
}

/** Requests to one lab's API. */
export const caller = (base: string): Call => async <T,>(method: string, path: string, body?: unknown, signal?: AbortSignal) => (await request(base + path, method, body, signal)).json().catch(() => ({})) as Promise<T>;
