import { useEffect, useRef, useState } from "react";

/** True from the first time enough of the element is on the screen. */
export function useSeen<T extends HTMLElement>(share = 0.35) {
  const box = useRef<T>(null), [seen, setSeen] = useState(false);
  useEffect(() => {
    const eye = new IntersectionObserver(([e]) => { if (e?.isIntersecting) { setSeen(true); eye.disconnect(); } }, { threshold: share });
    if (box.current) eye.observe(box.current);
    return () => eye.disconnect();
  }, [share]);
  return [box, seen] as const;
}
