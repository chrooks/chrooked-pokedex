/* The "Progression maps" section of the Targets tab: one button per namespace
   that carries a committed map. Opening one sets ?map=<slug>. */

import type { EngineKey, ProgressionMapSummary } from "../../types";
import { engineLabel } from "../../lib/targets";

type Props = {
  maps: ProgressionMapSummary[];
  onOpen: (slug: string) => void;
};

export function ProgressionMapsList({ maps, onOpen }: Props) {
  if (maps.length === 0) return null; // Empty State lands with #145.
  return (
    <section className="progression-maps" id="progression-maps" aria-labelledby="progression-maps-title">
      <h2 className="progression-maps__title" id="progression-maps-title">
        Progression maps
      </h2>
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
    </section>
  );
}
