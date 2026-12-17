import { useEffect, useRef, useState, type RefObject } from 'react';

/** A y-axis that starts and ends on round numbers, with a handful of gridlines. */
export interface Scale {
  min: number;
  max: number;
  ticks: number[];
}

/**
 * Picks a step of 1, 2, 2.5 or 5 × a power of ten so the gridlines read as
 * `$0, $100K, $200K` instead of `$0, $87K, $174K`. When there is nothing to
 * draw it still returns a usable range, so an empty chart keeps its shape.
 */
export function niceScale(min: number, max: number, target = 4, empty = 100_000): Scale {
  const lo = Math.min(min, 0);
  const hi = Math.max(max, 0);
  if (lo === 0 && hi === 0) return niceScale(0, empty, target, empty);

  const raw = (hi - lo) / target;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((factor) => factor * magnitude).find((s) => s >= raw)!;
  const start = Math.floor(lo / step) * step;
  const end = Math.ceil(hi / step) * step;

  const ticks: number[] = [];
  for (let value = start; value <= end + step / 2; value += step) ticks.push(Math.round(value));
  return { min: start, max: end, ticks };
}

/** The element's width, kept up to date as the window or the layout around it changes. */
export function useWidth<T extends HTMLElement>(): [RefObject<T>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    setWidth(element.getBoundingClientRect().width);
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return [ref, width];
}

/** A bar with only its top corners rounded, so it sits flat on the baseline. */
export function topRounded(x: number, y: number, width: number, height: number, radius: number) {
  const r = Math.min(radius, width / 2, Math.abs(height));
  if (height === 0) return '';
  if (height < 0) {
    // A bar that hangs below the baseline rounds its bottom corners instead.
    const bottom = y - height;
    return `M${x},${y} H${x + width} V${bottom - r} a${r},${r} 0 0 1 ${-r},${r} H${x + r} a${r},${r} 0 0 1 ${-r},${-r} Z`;
  }
  return `M${x},${y + height} V${y + r} a${r},${r} 0 0 1 ${r},${-r} H${x + width - r} a${r},${r} 0 0 1 ${r},${r} V${y + height} Z`;
}
