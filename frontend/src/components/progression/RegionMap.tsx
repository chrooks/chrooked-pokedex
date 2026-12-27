/* The region map: one numbered marker per placed location, colored by typical
   level, ringed when the type filter matches. The SVG viewBox is the camera:
   wheel or pinch zooms about the pointer, drag pans, markers counter-scale so
   they stay the same size. Ported from the standalone template's renderMap. */

import { useEffect, useMemo, useRef, useState } from "react";
import type { ProgressionLocation } from "../../types";
import {
  clampCamera,
  fullCamera,
  levelColor,
  markerPositions,
  rampGradient,
  zoomCamera,
  ZOOM_MAX,
  ZOOM_STEP,
  type Camera,
} from "../../lib/progression";
import { useProgression } from "./context";

/** Pointer travel (px) before a press becomes a drag instead of a click. */
const DRAG_THRESHOLD = 4;

type Props = {
  ordered: ProgressionLocation[];
  regionUrl: string;
  selected: string | null;
  maxLevel: number;
  onSelect: (name: string) => void;
};

function typeVar(type: string): string {
  return `var(--type-${type.toLowerCase()})`;
}

export function RegionMap({ ordered, regionUrl, selected, maxLevel, onSelect }: Props) {
  const { data, matcher, type } = useProgression();
  const { w: MAP_W, h: MAP_H, tile } = data.map;
  const [cam, setCam] = useState<Camera>(() => fullCamera(MAP_W, MAP_H));
  const [dragging, setDragging] = useState(false);
  const svgRef = useRef<SVGSVGElement>(null);
  const camRef = useRef(cam);
  camRef.current = cam;
  const gesture = useRef({
    pts: new Map<number, [number, number]>(),
    last: null as [number, number] | null,
    pinch: null as number | null,
    moved: false,
  });

  const step = useMemo(() => new Map(ordered.map((l, i) => [l.name, i + 1])), [ordered]);
  const placed = useMemo(() => ordered.filter((l) => l.pts.length), [ordered]);
  const offMap = useMemo(() => ordered.filter((l) => !l.pts.length), [ordered]);
  const pos = useMemo(() => markerPositions(placed, tile), [placed, tile]);

  function toMap(cx: number, cy: number): [number, number] {
    const svg = svgRef.current;
    const v = camRef.current;
    if (!svg) return [v.x + v.w / 2, v.y + v.h / 2];
    const r = svg.getBoundingClientRect();
    return [v.x + ((cx - r.left) / r.width) * v.w, v.y + ((cy - r.top) / r.height) * v.h];
  }
  function zoomAt(factor: number, px: number, py: number) {
    setCam((v) => zoomCamera(v, factor, px, py, MAP_W, MAP_H));
  }

  // Wheel must be a non-passive listener so it can stop the page scrolling.
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const [px, py] = toMap(e.clientX, e.clientY);
      zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0025)), px, py);
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
    // toMap/zoomAt read refs and the stable map size only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [MAP_W, MAP_H]);

  function onPointerDown(e: React.PointerEvent<SVGSVGElement>) {
    if (e.pointerType === "mouse" && e.button !== 0) return; // right/middle click never pans
    const g = gesture.current;
    g.pts.set(e.pointerId, [e.clientX, e.clientY]);
    g.moved = false;
    g.last = [e.clientX, e.clientY];
    if (g.pts.size === 2) {
      const [a, b] = [...g.pts.values()];
      g.pinch = Math.hypot(a[0] - b[0], a[1] - b[1]);
    }
  }
  function onPointerMove(e: React.PointerEvent<SVGSVGElement>) {
    const g = gesture.current;
    const svg = svgRef.current;
    if (!g.pts.has(e.pointerId) || !svg || !g.last) return;
    g.pts.set(e.pointerId, [e.clientX, e.clientY]);
    if (g.pts.size === 2 && g.pinch) {
      const [a, b] = [...g.pts.values()];
      const d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      const [px, py] = toMap((a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      g.moved = true;
      zoomAt(d / g.pinch, px, py);
      g.pinch = d;
      return;
    }
    const dx = e.clientX - g.last[0];
    const dy = e.clientY - g.last[1];
    if (!g.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD) return;
    if (!g.moved) {
      g.moved = true;
      svg.setPointerCapture(e.pointerId);
      setDragging(true);
    }
    g.last = [e.clientX, e.clientY];
    const r = svg.getBoundingClientRect();
    setCam((v) =>
      clampCamera(
        { ...v, x: v.x - (dx / r.width) * v.w, y: v.y - (dy / r.height) * v.h },
        MAP_W,
        MAP_H,
      ),
    );
  }
  function onPointerEnd(e: React.PointerEvent<SVGSVGElement>) {
    const g = gesture.current;
    g.pts.delete(e.pointerId);
    if (g.pts.size < 2) g.pinch = null;
    // Lifting one finger of a pinch: keep panning from the finger still down.
    const rest = [...g.pts.values()][0];
    if (rest) g.last = rest;
    setDragging(false);
    // Let the click that ends a drag see `moved` before it resets.
    setTimeout(() => {
      g.moved = false;
    }, 0);
  }

  const k = MAP_W / cam.w; // zoom factor; markers counter-scale by 1/k
  const centre = (): [number, number] => [cam.x + cam.w / 2, cam.y + cam.h / 2];
  const label = (l: ProgressionLocation) =>
    `${step.get(l.name)}. ${l.name}${l.lvl ? ` — ~Lv. ${l.lvl}` : ""}`;

  return (
    <>
      <div className="pm-mapwrap">
        <svg
          ref={svgRef}
          className={`pm-map${dragging ? " pm-map--dragging" : ""}`}
          viewBox={`${cam.x} ${cam.y} ${cam.w} ${cam.h}`}
          role="group"
          aria-label="Region map"
          data-testid="progression-map"
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerEnd}
          onPointerCancel={onPointerEnd}
          onDoubleClick={(e) => zoomAt(ZOOM_STEP, ...toMap(e.clientX, e.clientY))}
        >
          <image href={regionUrl} x="0" y="0" width={MAP_W} height={MAP_H} className="pm-map__image" />
          <polyline
            className="pm-path"
            vectorEffect="non-scaling-stroke"
            points={placed.map((l) => pos.get(l.name)!.join(",")).join(" ")}
          />
          {placed
            .slice()
            .reverse()
            .map((l) => {
              const [x, y] = pos.get(l.name)!;
              const m = type ? matcher.locMatch(l, type) : null;
              const cls = `pm-marker${type && !m ? " pm-dim" : ""}${selected === l.name ? " pm-sel" : ""}`;
              return (
                <g
                  key={l.name}
                  className={cls}
                  data-loc={l.name}
                  role="button"
                  tabIndex={0}
                  aria-label={label(l)}
                  aria-pressed={selected === l.name}
                  onClick={() => {
                    if (!gesture.current.moved) onSelect(l.name);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelect(l.name);
                    }
                  }}
                >
                  <title>{label(l)}</title>
                  <g transform={`translate(${x} ${y}) scale(${1 / k})`}>
                    {m && (
                      <circle
                        className={`pm-ring${m === "evo" ? " pm-ring--evo" : ""}`}
                        r="10.5"
                        stroke={typeVar(type!)}
                      />
                    )}
                    <circle className="pm-dot" r="7" fill={levelColor(l.lvl, maxLevel)} />
                    <text y=".3">{step.get(l.name)}</text>
                  </g>
                </g>
              );
            })}
        </svg>
        <div className="pm-zoom">
          <button
            type="button"
            title="Zoom in"
            aria-label="Zoom in"
            disabled={k >= ZOOM_MAX - 1e-6}
            onClick={() => zoomAt(ZOOM_STEP, ...centre())}
          >
            <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
              <path d="M7 2h2v5h5v2H9v5H7V9H2V7h5Z" />
            </svg>
          </button>
          <button
            type="button"
            title="Zoom out"
            aria-label="Zoom out"
            disabled={k <= 1 + 1e-6}
            onClick={() => zoomAt(1 / ZOOM_STEP, ...centre())}
          >
            <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
              <path d="M2 7h12v2H2Z" />
            </svg>
          </button>
          <button
            type="button"
            title="Reset view"
            aria-label="Reset view"
            onClick={() => setCam(fullCamera(MAP_W, MAP_H))}
          >
            <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
              <path d="M8 2.5a5.5 5.5 0 1 1-5.2 3.7l1.9.6A3.5 3.5 0 1 0 8 4.5V7L4.5 3.5 8 0Z" />
            </svg>
          </button>
        </div>
        <div className="pm-zoomhint">Scroll or pinch to zoom · drag to pan</div>
      </div>

      {offMap.length > 0 && (
        <div className="pm-offmap">
          <span className="pm-label">Off the town map</span>
          {offMap.map((l) => {
            const m = type ? matcher.locMatch(l, type) : null;
            return (
              <button
                key={l.name}
                type="button"
                className={`${type && !m ? "pm-dim" : ""} ${selected === l.name ? "pm-sel" : ""}`}
                data-loc={l.name}
                aria-pressed={selected === l.name}
                onClick={() => onSelect(l.name)}
              >
                <span className="pm-num" style={{ background: levelColor(l.lvl, maxLevel) }}>
                  {step.get(l.name)}
                </span>
                {l.name}
              </button>
            );
          })}
        </div>
      )}

      <div className="pm-legend">
        <span>
          Lv. 1{" "}
          <span className="pm-ramp" style={{ background: `linear-gradient(90deg,${rampGradient()})` }} />{" "}
          Lv. {maxLevel}
        </span>
        <span>Dot colour = typical level met there</span>
        {type && (
          <>
            <span>
              <svg width="22" height="14" aria-hidden="true">
                <circle cx="11" cy="7" r="5.5" fill="none" stroke={typeVar(type)} strokeWidth="2" />
              </svg>{" "}
              has {type} now
            </span>
            <span>
              <svg width="22" height="14" aria-hidden="true">
                <circle cx="11" cy="7" r="5.5" fill="none" stroke={typeVar(type)} strokeWidth="2" strokeDasharray="3 2" />
              </svg>{" "}
              evolves into {type}
            </span>
          </>
        )}
      </div>
    </>
  );
}
