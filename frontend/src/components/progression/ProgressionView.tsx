/* A game's progression map inside the Targets tab (#144), at
   ?kind=targets&map=<slug>. Container: fetches the committed map, joins live
   Canon types from the dex list the app already holds, and owns the URL-backed
   view state (mloc / mtype / morder). Ported from the standalone page
   (the retired scripts/solar_eclipse_progression/template.html) — same layout and behavior,
   colored from the dex tokens. */

import { useCallback, useMemo, useState } from "react";
import { api } from "../../api";
import { useResource } from "../../hooks/useResource";
import type { UpdateFn, ViewState } from "../../hooks/useUrlState";
import {
  createMatcher,
  finalStoryLocation,
  maxLevel as computeMaxLevel,
  orderLocations,
  parseMapType,
  resolveSpecies,
} from "../../lib/progression";
import type { DexEntry, ProgressionMap, ProgressionMapSummary } from "../../types";
import { PokeballSpinner } from "../PokeballSpinner";
import { ProgressionContext, type ProgressionCtx } from "./context";
import { LevelCurve, LevelCurveLegend } from "./LevelCurve";
import { BackButton, ProgressionHeader } from "./ProgressionHeader";
import { LocationPanel } from "./LocationPanel";
import { RegionMap } from "./RegionMap";
import { TypePool } from "./TypePool";
import "./progression.css";

type Props = {
  slug: string;
  /** This map's row from /api/progression, or null if the list lacks it. */
  summary: ProgressionMapSummary | null;
  view: ViewState;
  update: UpdateFn;
};

/** "Pokémon Solar Eclipse v1.12.1" -> "Solar Eclipse". */
function shortTitle(game: string): string {
  return game.replace(/^Pokémon\s+/, "").replace(/\s+v\d[\d.]*$/, "");
}

/** The Error State: names the slug, carries the server's reason, one way out. */
export function ProgressionError({
  slug,
  message,
  onBack,
}: {
  slug: string;
  message: string;
  onBack: () => void;
}) {
  return (
    <div className="pm-error" role="alert" id="progression-error">
      <p className="pm-error__title">
        No progression map named <code className="mono">{slug}</code>
      </p>
      <p className="pm-error__detail">{message}</p>
      <BackButton onBack={onBack} />
    </div>
  );
}

export function ProgressionView({ slug, summary, view, update }: Props) {
  const fetcher = useMemo(
    () => (signal: AbortSignal) => api.progression(slug, signal),
    [slug],
  );
  const { data, error, isLoading } = useResource<ProgressionMap>(fetcher);
  // The same base-Canon dex list App fetches (a shared useResource cache hit),
  // so types are live: a Ruleset edit shows on the map with no rebuild.
  const dexRes = useResource<DexEntry[]>(api.dex);
  const onBack = useCallback(
    () => update({ map: null, mapLoc: null, mapType: null, mapOrder: "level" }),
    [update],
  );

  if (error !== null) return <ProgressionError slug={slug} message={error} onBack={onBack} />;
  // Wait for the dex too, so no species flashes "no Canon match" while it loads.
  // A failed dex fetch still renders, honestly flagged as game types.
  if (isLoading || data === null || (dexRes.data === null && dexRes.error === null)) {
    return (
      <div className="tab-loading">
        <PokeballSpinner label="Loading progression map…" />
      </div>
    );
  }
  return (
    <LoadedMap
      slug={slug}
      data={data}
      summary={summary}
      dex={dexRes.data}
      view={view}
      update={update}
      onBack={onBack}
    />
  );
}

type LoadedProps = Props & {
  data: ProgressionMap;
  dex: DexEntry[] | null;
  onBack: () => void;
};

function LoadedMap({ slug, data, summary, dex, view, update, onBack }: LoadedProps) {
  const type = parseMapType(view.mapType);
  const order = view.mapOrder;
  // The side panel opens on the pool when a type is already filtered (reload-safe).
  const [tab, setTab] = useState<"loc" | "pool">(type ? "pool" : "loc");

  const dexTypes = useMemo(
    () => new Map((dex ?? []).map((e) => [e.chrooked_id, e.types] as const)),
    [dex],
  );
  const species = useMemo(() => resolveSpecies(data, dexTypes), [data, dexTypes]);
  const matcher = useMemo(() => createMatcher(species), [species]);
  const ordered = useMemo(() => orderLocations(data.locations, order), [data.locations, order]);
  const maxLevel = useMemo(() => computeMaxLevel(data.locations), [data.locations]);
  const ctx: ProgressionCtx = useMemo(
    () => ({ slug, data, species, matcher, type, targetId: summary?.target_id ?? null, update }),
    [slug, data, species, matcher, type, summary, update],
  );

  const selIndex = Math.max(0, ordered.findIndex((l) => l.name === view.mapLoc));
  const selected = ordered[selIndex] ?? null;
  const select = (name: string) => update({ mapLoc: name });
  const pickType = (t: string) => {
    const next = type === t ? null : t;
    update({ mapType: next ? next.toLowerCase() : null });
    setTab(next ? "pool" : "loc");
  };
  const finalStory = finalStoryLocation(data.locations);
  const showPool = tab === "pool" && type !== null;
  const subtitle = `${data.game} · ${data.locations.length} places · ${data.source}`;

  return (
    <ProgressionContext.Provider value={ctx}>
      <div className="pm" id="progression-view" data-slug={slug}>
        <ProgressionHeader
          title={shortTitle(data.game)}
          subtitle={subtitle}
          order={order}
          hasDocsOrder={data.has_docs_order}
          type={type}
          onBack={onBack}
          onOrder={(mapOrder) => update({ mapOrder })}
          onPickType={pickType}
        />
        {/* Narrow widths drop the subtitle from the sticky row; it reads here instead. */}
        <div className="pm-sub pm-sub--below" id="progression-sub-below">
          {subtitle}
        </div>

        <div className="pm-main">
          <div className="pm-col">
            <section className="pm-card" aria-labelledby="pm-where">
              <h2 id="pm-where">Where — region map, numbered in progression order</h2>
              <RegionMap
                ordered={ordered}
                regionUrl={api.progressionRegionUrl(slug)}
                selected={selected?.name ?? null}
                maxLevel={maxLevel}
                onSelect={select}
              />
            </section>
            <section className="pm-card" aria-labelledby="pm-how">
              <h2 id="pm-how">How — level curve</h2>
              <LevelCurve
                ordered={ordered}
                order={order}
                selected={selected?.name ?? null}
                maxLevel={maxLevel}
                onSelect={select}
              />
              <LevelCurveLegend />
            </section>
          </div>

          <aside className="pm-card pm-side" id="progression-side" aria-label="Location detail">
            <div className="pm-tabs" role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={!showPool}
                className={!showPool ? "pm-on" : ""}
                onClick={() => setTab("loc")}
              >
                Location
              </button>
              <button
                type="button"
                role="tab"
                id="progression-pool-tab"
                aria-selected={showPool}
                className={showPool ? "pm-on" : ""}
                disabled={!type}
                onClick={() => setTab("pool")}
              >
                {type ? `${type} pool` : "Type pool"}
              </button>
            </div>
            {showPool ? (
              <TypePool
                ordered={ordered}
                onPick={(name) => {
                  setTab("loc");
                  select(name);
                }}
              />
            ) : (
              <LocationPanel loc={selected} step={selIndex + 1} maxLevel={maxLevel} />
            )}
            <div className="pm-caveat">
              Approximate. Order by level sorts story places by the median wild and trainer level,
              then post-game places (those {data.has_docs_order ? "the docs list" : "listed"} after{" "}
              {finalStory ?? "the final story place"}) the same way, so optional areas and revisits
              land where their levels fit. Gifts and statics come from the game's map events; their
              unlock conditions are not modelled. Bosses marked "later/rematch" sit far above the
              area's level. Types are the Canon dex (base snapshot + Ruleset Overrides), read live;
              "game:" shows where the unmodded game file differs. Evolutions stay as the game has
              them. Megas are left out of type matching.
            </div>
          </aside>
        </div>
      </div>
    </ProgressionContext.Provider>
  );
}
