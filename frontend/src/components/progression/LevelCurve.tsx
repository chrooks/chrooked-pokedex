/* The level curve: one column per location in the current order — wild level
   range, the middle half of trainer aces, and first-arrival bosses — with the
   post-game line when ordered by level. Click a column to select its place. */

import type { MapOrder } from "../../lib/progression";
import type { ProgressionLocation } from "../../types";
import { curveColumns, curveTop } from "../../lib/progression";

const W = 760;
const H = 230;
const P = { l: 30, r: 8, t: 10, b: 22 };
/** Above this many columns the x-axis step labels crowd out; drop them. */
const MAX_LABELLED_COLUMNS = 70;

type Props = {
  ordered: ProgressionLocation[];
  order: MapOrder;
  selected: string | null;
  maxLevel: number;
  onSelect: (name: string) => void;
};

export function LevelCurve({ ordered, order, selected, maxLevel, onSelect }: Props) {
  const top = curveTop(maxLevel);
  const cw = (W - P.l - P.r) / Math.max(1, ordered.length);
  const y = (v: number) => P.t + (H - P.t - P.b) * (1 - v / top);
  const ticks = Array.from({ length: top / 10 + 1 }, (_, i) => i * 10);
  const firstPost = ordered.findIndex((l) => l.postgame);
  const postX = P.l + firstPost * cw;

  return (
    <svg
      className="pm-chart"
      id="progression-level-curve"
      viewBox={`0 0 ${W} ${H}`}
      role="group"
      aria-label="Level curve"
    >
      {ticks.map((v) => (
        <g key={v}>
          <line className="pm-chart__ax" x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} />
          <text x={P.l - 4} y={y(v) + 3} textAnchor="end">
            {v}
          </text>
        </g>
      ))}
      {curveColumns(ordered).map(({ loc, wild, aces, bosses }, i) => {
        const x = P.l + i * cw;
        const cx = x + cw / 2;
        return (
          <g
            key={loc.name}
            className={`pm-chart__col${selected === loc.name ? " pm-sel" : ""}`}
            data-loc={loc.name}
            onClick={() => onSelect(loc.name)}
          >
            <title>{`${i + 1}. ${loc.name}`}</title>
            <rect className="pm-chart__hit" x={x} y={P.t} width={cw} height={H - P.t - P.b} />
            {wild && (
              <rect
                className="pm-chart__wild"
                x={cx - cw * 0.3}
                y={y(wild.hi) - 1}
                width={cw * 0.6}
                height={Math.max(2, y(wild.lo) - y(wild.hi) + 2)}
                rx="2"
              />
            )}
            {aces && (
              <>
                <line className="pm-chart__ace" x1={cx} x2={cx} y1={y(aces.q3)} y2={y(aces.q1)} />
                <circle className="pm-chart__ace-dot" cx={cx} cy={y(aces.median)} r="2.6" />
              </>
            )}
            {bosses.map((b, j) => (
              <rect
                key={j}
                className={b.gym ? "pm-chart__gym" : "pm-chart__boss"}
                x={cx - 3.5}
                y={y(b.level) - 3.5}
                width="7"
                height="7"
                transform={`rotate(45 ${cx} ${y(b.level)})`}
              />
            ))}
            {ordered.length < MAX_LABELLED_COLUMNS && (i + 1) % 5 === 0 && (
              <text x={cx} y={H - 8} textAnchor="middle">
                {i + 1}
              </text>
            )}
          </g>
        );
      })}
      {order === "level" && firstPost > 0 && (
        <g className="pm-chart__post">
          <line x1={postX} x2={postX} y1={P.t} y2={H - P.b} />
          <text x={postX + 4} y={P.t + 10}>
            post-game →
          </text>
        </g>
      )}
    </svg>
  );
}

export function LevelCurveLegend() {
  return (
    <div className="pm-legend">
      <span>
        <svg width="14" height="10" aria-hidden="true">
          <rect className="pm-chart__wild" x="3" y="0" width="8" height="10" rx="2" />
        </svg>{" "}
        wild level range
      </span>
      <span>
        <svg width="10" height="10" aria-hidden="true">
          <circle className="pm-chart__ace-dot" cx="5" cy="5" r="3.5" />
        </svg>{" "}
        trainer aces (middle half)
      </span>
      <span>
        <svg width="12" height="12" aria-hidden="true">
          <rect className="pm-chart__gym" x="2" y="2" width="8" height="8" transform="rotate(45 6 6)" />
        </svg>{" "}
        gym leader
      </span>
      <span>
        <svg width="12" height="12" aria-hidden="true">
          <rect className="pm-chart__boss" x="2" y="2" width="8" height="8" transform="rotate(45 6 6)" />
        </svg>{" "}
        other boss
      </span>
    </div>
  );
}
