/* The type pool: every species obtainable as or into the filtered type, listed
   at its first place in the current order. A row jumps to its location. */

import type { ProgressionLocation } from "../../types";
import { typePool } from "../../lib/progression";
import { useProgression } from "./context";
import { SpeciesCell } from "./SpeciesCell";

type Props = {
  ordered: ProgressionLocation[];
  onPick: (name: string) => void;
};

export function TypePool({ ordered, onPick }: Props) {
  const { matcher, type } = useProgression();
  if (!type) return null;
  const rows = typePool(ordered, type, matcher);
  if (!rows.length) {
    return <p className="pm-empty">No {type} Pokémon found in wild, gift, trade, or static data.</p>;
  }
  const direct = rows.filter((r) => r.match.kind === "direct").length;
  return (
    <div id="progression-pool">
      <div className="pm-loc-head">
        <h3 id="progression-pool-heading">{type} pool</h3>
      </div>
      <div className="pm-facts">
        {rows.length} species obtainable as or into {type} · {direct} already {type} on capture. Listed
        at their first place in the current order.
      </div>
      <table className="pm-table">
        <thead>
          <tr>
            <th className="pm-r">#</th>
            <th>Pokémon</th>
            <th>Where / how</th>
            <th className="pm-r">Lv.</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.key}
              className={`pm-pool-row ${r.match.kind === "direct" ? "pm-hit-direct" : "pm-hit-evo"}`}
              data-loc={r.loc.name}
              data-species={r.key}
              tabIndex={0}
              onClick={() => onPick(r.loc.name)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onPick(r.loc.name);
                }
              }}
            >
              <td className="pm-r">{r.step}</td>
              <td>
                <SpeciesCell spKey={r.key} />
              </td>
              <td>
                {r.loc.name}
                <div className="pm-note">
                  {r.how}
                  {r.more.length
                    ? ` · also ${r.more.length} more place${r.more.length > 1 ? "s" : ""}`
                    : ""}
                </div>
              </td>
              <td className="pm-r">{r.lv}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
