/* View state persisted in the URL query string, so a reload or a shared link
   restores the same tab, search, filter, and open species. A tiny replacement
   for a router: the tool is one page, so we sync a handful of params by hand. */

import { useCallback, useSyncExternalStore } from "react";
import type { KindKey } from "../types";
import type { ColumnKey } from "../lib/dexColumns";
import type { FilterEntry } from "../lib/dexFilters";
import type { SortKey } from "../lib/dexSort";
import {
  decodeFilter,
  decodeHidden,
  decodeSort,
  encodeFilter,
  encodeHidden,
  encodeSort,
} from "../lib/dexViewCodec";
import { decodeParty, encodeParty, type PartyMember } from "../lib/teamViewCodec";
import { decodeMakeover, encodeMakeover, MAKEOVER_PARAMS } from "../lib/makeoverUrlCodec";
import type { DesignStage, Stage } from "../lib/makeoverStages";

export type DexLayout = "grid" | "table";

export interface ViewState {
  kind: KindKey;
  query: string;
  editedOnly: boolean;
  /** Expand every match to its whole evolution line (dex only). */
  evoLine: boolean;
  /** Keep only species owned in the synced Rejuv save (Rejuv dex only). */
  caughtOnly: boolean;
  selected: string | null;
  /** How the open species renders: the side panel (default) or full-page. */
  detail: "panel" | "full";
  layout: DexLayout;
  /** The boolean filter tree (applies to both grid and table). */
  filter: FilterEntry[];
  /** Multi-key sort, priority-ordered (table-only effect). */
  sort: SortKey[];
  /** Hidden data columns (table-only effect). */
  hidden: ColumnKey[];
  /** A Target id whose backdrop the dex is showing (target ⊕ Ruleset), or null
      for the base ⊕ Ruleset canon. Set from the Targets panel after a preview. */
  backdrop: string | null;
  /** The Team tab's party: up to six species (+ optional ability), shareable via
      the URL like every other view state. */
  party: PartyMember[];
  /** The Team pool's free-text search. Its own param (`tq`) so it never bleeds
      into the dex rail's `q` — the same no-cross-bleed rule the entity tabs
      follow for their filter params (D3). */
  poolQuery: string;
  /** Team pool: hide every species already sharing a type with the party, so
      only the ones widening the team's type coverage remain. */
  poolNewTypes: boolean;
  /** Team matchups: treat every one of a member's abilities as active at once,
      so all its immunities, resists, and weaknesses show together. */
  teamRedux: boolean;
  /** Team tab: Offensive Coverage expanded (collapsed by default). */
  teamOffense: boolean;
  /** Team tab: sort the pool by team fit and show each card's reasons. */
  teamSuggest: boolean;
  /** The Makeover Workbench anchor species (its chrooked_id), or null when the
      workbench is closed. URL-persisted so a reload restores it. */
  makeover: string | null;
  /** The active makeover stage, or null to derive it from the Ruleset state. */
  makeoverStage: Stage | null;
  /** An explicit à-la-carte stage seed for the workbench (deep links from a
      profile section's suggest button), or null for smart defaults. */
  makeoverSelect: DesignStage[] | null;
  /** Targets tab: the open progression map's namespace slug (#144), or null. */
  map: string | null;
  /** Progression map: the selected location name, or null for the first. */
  mapLoc: string | null;
  /** Progression map: the monotype filter as a type slug ("fire"), or null. */
  mapType: string | null;
  /** Progression map: location order — by typical level (default) or docs. */
  mapOrder: "level" | "docs";
}

const KINDS: readonly KindKey[] = [
  "dex",
  "moves",
  "abilities",
  "type-chart",
  "team",
  "behaviors",
  "mods",
  "statuses",
  "targets",
  "ledger",
  "companion",
];

// useSyncExternalStore requires a STABLE snapshot: getSnapshot must return the
// same object until the store actually changes, or React re-renders forever.
// We cache by the raw query string and only rebuild when it differs.
let cachedSearch: string | null = null;
let cachedState: ViewState | null = null;

function readState(): ViewState {
  const search = window.location.search;
  if (cachedSearch === search && cachedState !== null) {
    return cachedState;
  }
  const params = new URLSearchParams(search);
  const rawKind = params.get("kind");
  const kind = (KINDS as string[]).includes(rawKind ?? "")
    ? (rawKind as KindKey)
    : "dex";
  cachedSearch = search;
  const mk = decodeMakeover(params);
  cachedState = {
    kind,
    query: params.get("q") ?? "",
    editedOnly: params.get("edited") === "1",
    evoLine: params.get("line") === "1",
    caughtOnly: params.get("caught") === "1",
    selected: params.get("id"),
    detail: params.get("detail") === "full" ? "full" : "panel",
    layout: params.get("view") === "table" ? "table" : "grid",
    filter: decodeFilter(params.get("filter")),
    sort: decodeSort(params.get("sort")),
    hidden: decodeHidden(params.get("hide")),
    backdrop: params.get("backdrop"),
    party: decodeParty(params.get("team")),
    poolQuery: params.get("tq") ?? "",
    poolNewTypes: params.get("tnew") === "1",
    teamRedux: params.get("tredux") === "1",
    teamOffense: params.get("toff") === "1",
    teamSuggest: params.get("tsuggest") === "1",
    makeover: mk.species,
    makeoverStage: mk.stage,
    makeoverSelect: mk.selected,
    map: params.get("map"),
    mapLoc: params.get("mloc"),
    mapType: params.get("mtype"),
    mapOrder: params.get("morder") === "docs" ? "docs" : "level",
  };
  return cachedState;
}

function subscribe(callback: () => void): () => void {
  window.addEventListener("popstate", callback);
  window.addEventListener("chrooked:urlchange", callback);
  return () => {
    window.removeEventListener("popstate", callback);
    window.removeEventListener("chrooked:urlchange", callback);
  };
}

/** The params useUrlState owns; everything else (the moves/abilities entity
    params: mfilter/msort/mhide, afilter/asort/ahide) is preserved untouched so
    each tab keeps its own control state with no cross-bleed (D3). */
const OWNED_PARAMS = [
  "kind",
  "q",
  "edited",
  "line",
  "caught",
  "id",
  "detail",
  "view",
  "filter",
  "sort",
  "hide",
  "backdrop",
  "team",
  "tq",
  "tnew",
  "tredux",
  "toff",
  "tsuggest",
  "map",
  "mloc",
  "mtype",
  "morder",
  ...MAKEOVER_PARAMS,
] as const;

/** The query string a view state writes, starting from `base` (the live search)
    so params we do not own survive. Pure: `writeState` and `hrefFor` share it. */
export function toSearch(next: ViewState, base: string): string {
  // Start from the base params so foreign keys survive, then rewrite only ours.
  const params = new URLSearchParams(base);
  for (const key of OWNED_PARAMS) params.delete(key);
  if (next.kind !== "dex") params.set("kind", next.kind);
  if (next.query) params.set("q", next.query);
  if (next.editedOnly) params.set("edited", "1");
  if (next.evoLine) params.set("line", "1");
  if (next.caughtOnly) params.set("caught", "1");
  if (next.selected) params.set("id", next.selected);
  if (next.detail === "full") params.set("detail", "full");
  if (next.layout === "table") params.set("view", "table");
  if (next.filter.length) params.set("filter", encodeFilter(next.filter));
  if (next.sort.length) params.set("sort", encodeSort(next.sort));
  if (next.hidden.length) params.set("hide", encodeHidden(next.hidden));
  if (next.backdrop) params.set("backdrop", next.backdrop);
  if (next.party.length) params.set("team", encodeParty(next.party));
  if (next.poolQuery) params.set("tq", next.poolQuery);
  if (next.poolNewTypes) params.set("tnew", "1");
  if (next.teamRedux) params.set("tredux", "1");
  if (next.teamOffense) params.set("toff", "1");
  if (next.teamSuggest) params.set("tsuggest", "1");
  // The map params belong to the Targets tab; leaving it drops them, the same
  // way a tab switch never carries another tab's view state along.
  const onMap = next.kind === "targets" && next.map;
  if (onMap) {
    params.set("map", next.map as string);
    if (next.mapLoc) params.set("mloc", next.mapLoc);
    if (next.mapType) params.set("mtype", next.mapType);
    if (next.mapOrder === "docs") params.set("morder", "docs");
  }
  encodeMakeover(params, {
    species: next.makeover,
    stage: next.makeoverStage,
    selected: next.makeoverSelect,
  });
  return params.toString();
}

function writeState(next: ViewState, push: boolean): void {
  const search = toSearch(next, window.location.search);
  const url = search ? `?${search}` : window.location.pathname;
  if (push) window.history.pushState(null, "", url);
  else window.history.replaceState(null, "", url);
  window.dispatchEvent(new Event("chrooked:urlchange"));
}

/** Each tab remembers its own search text. Leaving a tab stashes its query here
    and the arriving tab restores its own (or starts clear), so "blastoise" on
    Species never shows up on Abilities and comes back when you return.
    ponytail: session-only memory; the URL still carries only the active tab's q. */
const queryByKind = new Map<KindKey, string>();

/** Swap the query on a tab change unless the caller set one explicitly
    (deep links like the ledger "History" button pass their own). */
export function withTabQuery(prev: ViewState, patch: Partial<ViewState>): Partial<ViewState> {
  if (patch.kind === undefined || patch.kind === prev.kind || "query" in patch) return patch;
  queryByKind.set(prev.kind, prev.query);
  return { ...patch, query: queryByKind.get(patch.kind) ?? "" };
}

/** The href a patch would navigate to, for a real link (new tab, copy link).
    A plain click still goes through `update`; this never touches the store. */
export function hrefFor(patch: Partial<ViewState>): string {
  const search = toSearch({ ...readState(), ...patch }, window.location.search);
  return search ? `?${search}` : window.location.pathname;
}

export interface UpdateOptions {
  /** Add a history entry (a jump the browser Back button should undo), instead
      of rewriting the current one. Default false: typing, filters, and panel
      toggles replace, so Back never steps through every keystroke. */
  push?: boolean;
}

export type UpdateFn = (patch: Partial<ViewState>, opts?: UpdateOptions) => void;

/** Merge a patch into the live view state and write it to the URL. */
export function applyPatch(patch: Partial<ViewState>, opts: UpdateOptions = {}): void {
  const prev = readState();
  writeState({ ...prev, ...withTabQuery(prev, patch) }, opts.push ?? false);
}

export function useUrlState(): [ViewState, UpdateFn] {
  const state = useSyncExternalStore(subscribe, readState, readState);

  const update = useCallback<UpdateFn>((patch, opts) => applyPatch(patch, opts), []);

  return [state, update];
}
