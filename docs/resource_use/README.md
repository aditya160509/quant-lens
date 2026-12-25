# Resource use, 25 Dec 2026

One quick pass on an Apple M4, 10 cores, 16 GB. Version `a9ee9de`, production frontend build. MB is the memory footprint Activity Monitor shows. CPU 100% is one full core.

Not a full test: 20 of about 50 pages, 4 to 10 seconds each. Backend memory builds up from page to page, so a row shows the total so far, not that page alone.

## Who uses what

| Process | Idle | Peak | CPU peak |
|---|---|---|---|
| Backend (Python) | about 580 MB fresh, 2,360 MB after the pass | 3,060 MB | 294% |
| Browser tab | 180 to 240 MB | 441 MB | 62% |
| Next server | 102 to 115 MB | 522 MB (first run) | 69% |
| Claude app's GPU process, shared with the app | about 550 MB | 741 MB | 20% |
| `pnpm build` | | 2,915 MB (largest process) | 38.6 s of CPU in 13 s |

The backend is the problem. After the pass it sat at 0% CPU and still held 2.36 GB.

## Per page

Fresh backend, visited in this order. CPU is average / peak.

| Page | Backend MB peak | Backend CPU | Tab MB peak |
|---|---|---|---|
| /portfolio | 583 | 3 / 16% | 267 |
| /portfolio/risk | 583 | 2 / 6% | 291 |
| /factors | 1,315 | 102 / 157% | 314 |
| /factors/library | 1,389 | 101 / 145% | 319 |
| /factors/risk | 1,278 | 37 / 126% | 340 |
| /volatility | 1,841 | 85 / 172% | 401 |
| /volatility/screen | 1,833 | 9 / 31% | 394 |
| /studio | 1,870 | 23 / 92% | 405 |
| /studio/build | 1,980 | 7 / 42% | 438 |
| /studio/data | 3,060 | 84 / 188% | 418 |
| /ml | 2,430 | 1 / 5% | 382 |
| /ml/volatility | 2,547 | 6 / 25% | 370 |
| /research | 2,548 | 1 / 8% | 441 |

Portfolio was empty, so its numbers are a floor.

Screener studies, from the earlier run (top 500 by liquidity, 2 years). Composite and Backtest overlapped, so they share CPU and memory.

| Study | Seen running for | Backend MB peak | Backend CPU |
|---|---|---|---|
| Screen | 2 s | 1,264 | 124 / 143% |
| Composite score | 32 s | 1,833 | 151 / 221% |
| Backtest | 16 s, not seen to finish | 1,833 | 176 / 221% |

## Heaviest requests

CPU and memory cover the whole backend while the request ran, so overlapping requests share them.

| Request | Slowest | Memory added |
|---|---|---|
| POST volatility `vonow` | 2.6 s | 519 MB |
| POST factors `fanow` | 2.5 s | 208 MB |
| GET `/studio-v3/data/symbols` | 2.2 s | 472 MB |
| GET `/screener-v2/breadth` | 2.1 s | 600 MB |
| POST factors `farisk` | 1.9 s | 196 MB |
| GET factors `names` | 1.8 s | 997 MB |
| GET `/labs/research/v2/universes` | 1.4 s | 53 MB |
| GET `/labs/research/v2/universe` | 1.2 s | 556 MB |
| GET `/screener-v2/data-range` | 0.8 s | 1,137 MB |

Largest replies: Screen result 1,994 KB, `/screener-v2/features` 335 KB, `/studio-v3/bars` 316 KB, sparklines 236 KB. Only the ML and Research routes are compressed.

## What the backend holds, at 2,467 MB

| Holder | MB |
|---|---|
| `studio_v3/core/data_browser.py` `_frame`: every ticker's full price history | 238 |
| `vol_lab/core/forecast.py` `_DONE` | 78 |
| `factor_lab/core/build.py` `_made` | 44 |
| `screener_v2/core/data_loader.py` fundamentals | 18 |
| `screener_v2/core/snapshots.py` `_packs` | 14 |
| `screener_v2/core/lookup.py` `_cache` | 9 |
| Everything else found | about 10 |
| Freed but still kept by the system allocator | about 273 |
| Not traced | about 1,780 |

macOS reports 1.2 GB as live allocations, so most of the untraced part is really in use, not just waiting to be returned. The backend had 73 threads.

## Frontend scripts

`.next/static` is 14 MB. The two largest files are 4.6 MB (Plotly, used by the Volatility drawings and the Studio sweep map) and 1.2 MB (not identified). Screener pages load 2.9 MB of script. Studio Build uses 80 MB of JavaScript memory; Screener uses 24 to 28 MB.

## Bugs found

1. **The backend crashes on Mac when two calculations overlap.** Numba's default thread pool on this Mac stops the whole process: "Concurrent access has been detected". 34 functions in `factor_lab` and `vol_lab` use it. It happened when Volatility opened while other work was running, and a six-thread test reproduced it. Starting with Homebrew's `libomp` and `NUMBA_THREADING_LAYER=omp` passed the same test.
2. **`a9ee9de` does not build on Mac.** `Tunnel.tsx` and `tunnel.ts` differ only by case. Renaming `tunnel.ts` to `tunnelScene.ts` fixes it.
3. **Refetch on every return to the tab.** `cardSync.ts` calls `/studio-v3/cards` each time the page becomes visible, with no minimum gap. The calls seen about every 2 seconds were probably the test tool toggling visibility, so this is likely minor in normal use.
4. **`turbopackMemoryLimit` in `next.config.mjs` does nothing.** Next 16.4.5 rejects it as an unknown key.

## Where to cut first

1. Fix the crash.
2. Trace the 1.78 GB with a memory profiler. It is the largest item by far.
3. `data_browser._frame`: read one ticker at a time, or release it after building the summary. 238 MB held, and part of the 3 GB peak.
4. `data-range`, factor `names`, `breadth`, `universe`: small replies (0.4 to 86 KB) that cost 0.5 to 1.1 GB while they run. Read only the needed columns, or save the answer.
5. Compress the Screener and Studio replies.
6. Swap full Plotly for a smaller build.
