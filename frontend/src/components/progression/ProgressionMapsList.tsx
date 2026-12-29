/* The "Progression maps" section of the Targets tab: one button per namespace
   that carries a committed map. Opening one sets ?map=<slug>. With none, an
   Empty State says how a map is built and committed (#145). */

import type { EngineKey, ProgressionMapSummary } from "../../types";
import { engineLabel } from "../../lib/targets";

type Props = {
  /** null while the list loads (or failed), so the Empty State never flashes. */
  maps: ProgressionMapSummary[] | null;
  onOpen: (slug: string) => void;
};

export function ProgressionMapsList({ maps, onOpen }: Props) {
  if (maps === null) return null;
  return (
    <section className="progression-maps" id="progression-maps" aria-labelledby="progression-maps-title">
      <h2 className="progression-maps__title" id="progression-maps-title">
        Progression maps
      </h2>
      {maps.length === 0 ? <MapsEmptyState /> : <MapsList maps={maps} onOpen={onOpen} />}
    </section>
  );
}

function MapsEmptyState() {
  return (
    <div className="progression-maps__empty" id="progression-maps-empty">
      <p className="progression-maps__empty-title">No progression maps yet.</p>
      <p className="progression-maps__empty-body">
        A map is built from a game's own data with an extractor script (
        <code className="mono">scripts/progression/essentials19/run.sh</code> for
        Essentials v19 games), then committed under{" "}
        <code className="mono">ruleset/targets/&lt;namespace&gt;/progression/</code>.
        Once it's pushed and deployed, it shows up here.
      </p>
    </div>
  );
}

function MapsList({ maps, onOpen }: { maps: ProgressionMapSummary[]; onOpen: Props["onOpen"] }) {
  return (
    <ul className="progression-maps__list">
      {maps.map((m) => (
        <li key={m.slug}>
          <button
            type="button"
            className="progression-maps__item"
            id={`progression-map-${m.slug}`}
            data-slug={m.slug}
            onClick={() => onOpen(m.slug)}
          >
            <span className="progression-maps__label">{m.label}</span>
            <span className="progression-maps__meta">
              {m.slug}
              {m.engine ? ` · ${engineLabel(m.engine as EngineKey)}` : ""}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
