/** The world, with an A cut into it as a mountain. It takes the colour of the text around it. */
export const MARK = ["M12 1.6A10.4 10.4 0 0 0 3.3 17.7L12 4.9l8.7 12.8A10.4 10.4 0 0 0 12 1.6z", "M5 19.7 12 9.5l7 10.2a10.4 10.4 0 0 1-14 0z"] as const;
export const Mark = () => <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden className="ws-mark">{MARK.map((d) => <path key={d} d={d} />)}</svg>;
