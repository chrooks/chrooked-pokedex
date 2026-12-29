/* Pure progression-map logic (#144 M3), ported from the standalone page (the
   retired scripts/solar_eclipse_progression/template.html, see git history):
   ordering, the live type join, type matching with evolution paths, the per-type pool, the level ramp, marker
   placement, the zoom camera, and the level-curve columns. No React, no DOM. */

import type {
  ProgressionBoss,
  ProgressionEvo,
  ProgressionGift,
  ProgressionLocation,
  ProgressionMap,
  ProgressionWild,
} from "../types";
import { TYPES } from "./format";
import type { ViewState } from "../hooks/useUrlState";

export type MapOrder = "level" | "docs";

/** "FIRE" / "fire" / "Fire" -> "Fire" (the dex's display form). */
export function typeName(raw: string): string {
  const t = raw.trim().toLowerCase();
  return t.charAt(0).toUpperCase() + t.slice(1);
}

/** A URL `mtype` value -> a known display type, or null. */
export function parseMapType(raw: string | null): string | null {
  if (!raw) return null;
  const t = typeName(raw);
  return (TYPES as readonly string[]).includes(t) ? t : null;
}

/** The label for the second order mode: the docs' order when the map has one, else the game's. */
export function orderLabel(order: MapOrder, hasDocsOrder: boolean): string {
  if (order === "level") return "By level";
  return hasDocsOrder ? "Docs order" : "Map order";
}

/** The collapsed view-options summary: "By level · All types", "Docs order · Dark". */
export function viewSummary(order: MapOrder, hasDocsOrder: boolean, type: string | null): string {
  return `${orderLabel(order, hasDocsOrder)} · ${type ?? "All types"}`;
}

// ---- Names ---------------------------------------------------------------

const cap = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

/** A game symbol made readable when the map has no display name for it. */
export function prettySymbol(sym: string): string {
  return String(sym)
    .replace(/_\d+$/, "")
    .split(/(?=[A-Z][a-z])|_/)
    .map(cap)
    .join(" ")
    .replace(/\b(\w)(\w*)/g, (_m, a: string, b: string) => a.toUpperCase() + b.toLowerCase());
}

export function displayName(data: ProgressionMap, sym: string): string {
  return data.names[sym] ?? prettySymbol(sym);
}

export function speciesName(data: ProgressionMap, key: string): string {
  return data.species[key]?.name ?? displayName(data, key);
}

// ---- Live type join --------------------------------------------------------

export type TypeSource = "canon" | "game";

export interface ResolvedSpecies {
  key: string;
  name: string;
  chrooked_id: string | null;
  evos: ProgressionEvo[];
  /** Display-cased types: Canon dex when matched, else the game's own. */
  types: string[];
  source: TypeSource;
  /** The game's own types, display-cased. */
  gameTypes: string[];
  /** True when Canon types differ from what the unmodded game file says. */
  gameDiffers: boolean;
}

/** Where a map species name links: its dex profile, on the map's Target
    backdrop when one is registered, the base dex otherwise. The search clears
    so a stale filter never hides the species the user asked for. */
export function speciesLinkPatch(chrookedId: string, targetId: string | null): Partial<ViewState> {
  return { kind: "dex", selected: chrookedId, backdrop: targetId, query: "" };
}

/**
 * Join live Canon dex types onto the map's species. A species whose
 * `chrooked_id` is null, or names an id the dex does not serve, keeps its game
 * types and is flagged `source: "game"`.
 */
export function resolveSpecies(
  data: ProgressionMap,
  dexTypes: ReadonlyMap<string, readonly string[]>,
): Record<string, ResolvedSpecies> {
  const out: Record<string, ResolvedSpecies> = {};
  for (const [key, sp] of Object.entries(data.species)) {
    const gameTypes = sp.game_types.map(typeName);
    const live = sp.chrooked_id ? dexTypes.get(sp.chrooked_id) : undefined;
    const types = live && live.length ? live.map(typeName) : gameTypes;
    out[key] = {
      key,
      name: sp.name,
      chrooked_id: sp.chrooked_id,
      evos: sp.evos,
      types,
      source: live && live.length ? "canon" : "game",
      gameTypes,
      gameDiffers: !!live && live.length > 0 && types.join("/") !== gameTypes.join("/"),
    };
  }
  return out;
}

// ---- Ordering ----------------------------------------------------------------

/** By level: story places first, then post-game, each by typical level. */
export function orderLocations(
  locations: readonly ProgressionLocation[],
  order: MapOrder,
): ProgressionLocation[] {
  const L = [...locations];
  if (order === "level") {
    L.sort(
      (a, b) =>
        Number(a.postgame) - Number(b.postgame) ||
        (a.lvl ?? 999) - (b.lvl ?? 999) ||
        a.n - b.n,
    );
  }
  return L;
}

// ---- Type matching -------------------------------------------------------------

export type MatchKind = "direct" | "evo" | null;
export interface TypeMatch {
  kind: MatchKind;
  /** direct: every evolution leaves the type. */
  loses?: boolean;
  /** evo: the evolution steps that reach the type. */
  path?: ProgressionEvo[];
}

export interface TypeMatcher {
  match: (key: string, type: string) => TypeMatch;
  locMatch: (loc: ProgressionLocation, type: string) => MatchKind;
}

/** How each species relates to a type: has it now, evolves into it, or neither. */
export function createMatcher(species: Record<string, ResolvedSpecies>): TypeMatcher {
  const cache = new Map<string, TypeMatch>();

  function findPath(k: string, t: string, seen: string[]): ProgressionEvo[] | null {
    const sp = species[k];
    if (seen.includes(k) || !sp) return null;
    for (const e of sp.evos) {
      const next = species[e[0]];
      if (!next) continue;
      if (next.types.includes(t)) return [e];
      const rest = findPath(e[0], t, [...seen, k]);
      if (rest) return [e, ...rest];
    }
    return null;
  }

  function match(k: string, t: string): TypeMatch {
    const ck = `${k}|${t}`;
    const hit = cache.get(ck);
    if (hit) return hit;
    let res: TypeMatch = { kind: null };
    const sp = species[k];
    if (sp) {
      if (sp.types.includes(t)) {
        const kids = sp.evos.map((e) => e[0]).filter((c) => species[c]);
        const leaves =
          kids.length > 0 &&
          kids.every((c) => !species[c].types.includes(t) && !findPath(c, t, []));
        res = { kind: "direct", loses: leaves };
      } else {
        const path = findPath(k, t, []);
        if (path) res = { kind: "evo", path };
      }
    }
    cache.set(ck, res);
    return res;
  }

  function locMatch(loc: ProgressionLocation, t: string): MatchKind {
    let best: MatchKind = null;
    for (const x of [...loc.wild, ...loc.gifts]) {
      const m = match(x.sp, t).kind;
      if (m === "direct") return "direct";
      if (m === "evo") best = "evo";
    }
    return best;
  }

  return { match, locMatch };
}

// ---- Evolution text ------------------------------------------------------------

export function evoText(data: ProgressionMap, [, m, p]: ProgressionEvo): string {
  const disp = (s: string) => displayName(data, s);
  if (m === "Level") return `Lv. ${p}`;
  if (m === "Item") return `use ${disp(p)}`;
  if (m === "Happiness") return "friendship";
  if (m === "HappinessDay") return "friendship (day)";
  if (m === "HappinessNight") return "friendship (night)";
  if (m === "HasMove") return `knowing ${disp(p)}`;
  if (m === "Trade") return "trade";
  if (m === "TradeItem") return `trade holding ${disp(p)}`;
  if (m === "None" || !m) return "special";
  return `${m.replace(/([a-z])([A-Z])/g, "$1 $2")}${p ? " " + disp(p) : ""}`;
}

export function pathText(data: ProgressionMap, path: readonly ProgressionEvo[]): string {
  return path.map((e) => `→ ${speciesName(data, e[0])} (${evoText(data, e)})`).join(" ");
}

// ---- Level ramp ------------------------------------------------------------------

/** Sequential level ramp: teal (early) → green → amber → orange → red (late). */
export const LEVEL_RAMP: readonly [number, string][] = [
  [0, "#2c8c8a"],
  [0.35, "#7aa83a"],
  [0.6, "#d9a20f"],
  [0.8, "#d9622b"],
  [1, "#9c2531"],
];
export const NO_LEVEL_COLOR = "#8a847a";

export function maxLevel(locations: readonly ProgressionLocation[]): number {
  return Math.max(0, ...locations.map((l) => l.lvl ?? 0));
}

export function levelColor(lv: number | null, max: number): string {
  if (lv == null || max <= 0) return NO_LEVEL_COLOR;
  const x = Math.min(1, lv / max);
  const hex = (c: string) => [1, 3, 5].map((j) => parseInt(c.slice(j, j + 2), 16));
  for (let i = 1; i < LEVEL_RAMP.length; i++) {
    if (x <= LEVEL_RAMP[i][0]) {
      const [x0, c0] = LEVEL_RAMP[i - 1];
      const [x1, c1] = LEVEL_RAMP[i];
      const f = (x - x0) / (x1 - x0);
      const a = hex(c0);
      const b = hex(c1);
      return `rgb(${a.map((v, j) => Math.round(v + (b[j] - v) * f)).join(",")})`;
    }
  }
  return LEVEL_RAMP[LEVEL_RAMP.length - 1][1];
}

export function rampGradient(): string {
  return LEVEL_RAMP.map(([x, c]) => `${c} ${x * 100}%`).join(",");
}

// ---- Marker placement ----------------------------------------------------------

/** The median town-map point, in pixels (long routes pin to their middle). */
export function locationCenter(loc: ProgressionLocation, tile: number): [number, number] {
  const p = loc.pts;
  const xs = p.map((q) => q[0]).sort((a, b) => a - b);
  const ys = p.map((q) => q[1]).sort((a, b) => a - b);
  const mid = (arr: number[]) => arr[Math.floor(arr.length / 2)];
  const best = p.reduce(
    (acc, q) => {
      const d = Math.abs(q[0] - mid(xs)) + Math.abs(q[1] - mid(ys));
      return d < acc.d ? { q, d } : acc;
    },
    { q: p[0], d: 1e9 },
  ).q;
  return [best[0] * tile + tile / 2, best[1] * tile + tile / 2];
}

/** Marker position per placed location; markers on a shared tile are nudged. */
export function markerPositions(
  placed: readonly ProgressionLocation[],
  tile: number,
): Map<string, [number, number]> {
  const used = new Map<string, number>();
  return new Map(
    placed.map((l) => {
      const [x, y] = locationCenter(l, tile);
      const key = `${x},${y}`;
      const n = used.get(key) ?? 0;
      used.set(key, n + 1);
      return [l.name, [x + n * 9, y - n * 9] as [number, number]];
    }),
  );
}

// ---- Zoom camera (the SVG viewBox) -------------------------------------------------

export interface Camera {
  x: number;
  y: number;
  w: number;
  h: number;
}
export const ZOOM_MAX = 6;
export const ZOOM_STEP = 1.5;

export function fullCamera(mapW: number, mapH: number): Camera {
  return { x: 0, y: 0, w: mapW, h: mapH };
}

export function clampCamera(v: Camera, mapW: number, mapH: number): Camera {
  const w = Math.min(mapW, Math.max(mapW / ZOOM_MAX, v.w));
  const h = (w * mapH) / mapW;
  return {
    w,
    h,
    x: Math.min(mapW - w, Math.max(0, v.x)),
    y: Math.min(mapH - h, Math.max(0, v.y)),
  };
}

/** Zoom by `factor` keeping map point (px, py) fixed under the cursor. */
export function zoomCamera(
  v: Camera,
  factor: number,
  px: number,
  py: number,
  mapW: number,
  mapH: number,
): Camera {
  return clampCamera(
    {
      w: v.w / factor,
      h: v.h / factor,
      x: px - (px - v.x) / factor,
      y: py - (py - v.y) / factor,
    },
    mapW,
    mapH,
  );
}

// ---- Level curve -------------------------------------------------------------------

/** Placeholder trainers (level-1 dummies) do not describe an area. */
const MIN_REAL_LEVEL = 3;

export const maxLv = (b: { levels: number[] }) => Math.max(...b.levels);

export interface CurveColumn {
  loc: ProgressionLocation;
  wild: { lo: number; hi: number } | null;
  /** Trainer aces: middle half (q1..q3) and the median. */
  aces: { q1: number; q3: number; median: number } | null;
  /** First-arrival bosses only (late/rematch fights are left out). */
  bosses: { level: number; gym: boolean }[];
}

export function curveColumns(L: readonly ProgressionLocation[]): CurveColumn[] {
  return L.map((loc) => {
    const wild = loc.wild.length
      ? { lo: Math.min(...loc.wild.map((w) => w.min)), hi: Math.max(...loc.wild.map((w) => w.max)) }
      : null;
    const aceList = loc.trainers
      .filter((t) => t.levels.length)
      .map((t) => Math.max(...t.levels))
      .filter((v) => v >= MIN_REAL_LEVEL)
      .sort((a, b) => a - b);
    const aces = aceList.length
      ? {
          q1: aceList[Math.floor(aceList.length * 0.25)],
          q3: aceList[Math.floor(aceList.length * 0.75)],
          median: aceList[Math.floor(aceList.length / 2)],
        }
      : null;
    const bosses = loc.bosses
      .filter((b) => !b.late)
      .map((b) => ({ level: maxLv(b), gym: b.kind === "Gym" }));
    return { loc, wild, aces, bosses };
  });
}

/** Chart y-axis top: the max level rounded up past the next 10. */
export function curveTop(max: number): number {
  return Math.ceil((max + 10) / 10) * 10;
}

// ---- Location panel ------------------------------------------------------------------

export const METHOD_LABEL: Record<string, string> = {
  Land: "Grass",
  LandDay: "Grass (day)",
  LandNight: "Grass (night)",
  LandMorning: "Grass (morning)",
  Cave: "Cave",
  Water: "Surfing",
  OldRod: "Old Rod",
  GoodRod: "Good Rod",
  SuperRod: "Super Rod",
  RockSmash: "Rock Smash",
  HeadbuttLow: "Headbutt",
  HeadbuttHigh: "Headbutt",
  BugContest: "Bug Contest",
};

export const GIFT_LABEL: Record<ProgressionGift["kind"], string> = {
  gift: "Gift",
  trade: "In-game trade",
  static: "Static encounter",
};

export function giftLevel(g: ProgressionGift): string {
  return g.level != null ? String(g.level) : g.kind === "trade" ? "yours" : "?";
}

export const levelRange = (min: number, max: number) => (min === max ? `${min}` : `${min}–${max}`);

export interface WildRow {
  sp: string;
  min: number;
  max: number;
  /** Share of the table's total weight, 0–100 rounded. */
  rate: number;
}
export interface WildTable {
  label: string;
  rows: WildRow[];
}

/** Wild slots grouped per method (+ sub-area), merged per species, by rate. */
export function wildTables(loc: ProgressionLocation): WildTable[] {
  const groups = new Map<string, ProgressionWild[]>();
  for (const w of loc.wild) {
    const label = (METHOD_LABEL[w.method] ?? w.method) + (w.area !== loc.name ? ` — ${w.area}` : "");
    groups.set(label, [...(groups.get(label) ?? []), w]);
  }
  return [...groups.entries()].map(([label, ws]) => {
    const total = ws.reduce((a, w) => a + w.weight, 0);
    const merged = new Map<string, { sp: string; min: number; max: number; weight: number }>();
    for (const w of ws) {
      const e = merged.get(w.sp);
      merged.set(
        w.sp,
        e
          ? { ...e, weight: e.weight + w.weight, min: Math.min(e.min, w.min), max: Math.max(e.max, w.max) }
          : { sp: w.sp, min: w.min, max: w.max, weight: w.weight },
      );
    }
    const rows = [...merged.values()]
      .sort((a, b) => b.weight - a.weight)
      .map((e) => ({ sp: e.sp, min: e.min, max: e.max, rate: total ? Math.round((100 * e.weight) / total) : 0 }));
    return { label, rows };
  });
}

export interface LocationFacts {
  wildLo: number | null;
  wildHi: number | null;
  storyBosses: ProgressionBoss[];
  lateBosses: ProgressionBoss[];
  /** The highest story-boss ace here: the next level cap. */
  nextCap: number | null;
}

export function locationFacts(loc: ProgressionLocation): LocationFacts {
  const storyBosses = loc.bosses.filter((b) => !b.late);
  return {
    wildLo: loc.wild.length ? Math.min(...loc.wild.map((w) => w.min)) : null,
    wildHi: loc.wild.length ? Math.max(...loc.wild.map((w) => w.max)) : null,
    storyBosses,
    lateBosses: loc.bosses.filter((b) => b.late),
    nextCap: storyBosses.length ? Math.max(...storyBosses.map(maxLv)) : null,
  };
}

// ---- Type pool ----------------------------------------------------------------------

export interface PoolRow {
  key: string;
  match: TypeMatch;
  /** 1-based step in the current order where this species is first met. */
  step: number;
  loc: ProgressionLocation;
  how: string;
  lv: string;
  /** Other places it can also be met. */
  more: string[];
}

/** Every species obtainable as or into `type`, at its first place in order `L`. */
export function typePool(
  L: readonly ProgressionLocation[],
  type: string,
  matcher: TypeMatcher,
): PoolRow[] {
  const seen = new Map<string, PoolRow>();
  L.forEach((loc, i) => {
    const add = (key: string, how: string, lv: string) => {
      const m = matcher.match(key, type);
      if (!m.kind) return;
      const e = seen.get(key);
      if (e) {
        // Count each other place once (a gift and a wild slot at one place is one place).
        if (e.loc.name !== loc.name && !e.more.includes(loc.name)) {
          seen.set(key, { ...e, more: [...e.more, loc.name] });
        }
        return;
      }
      seen.set(key, { key, match: m, step: i + 1, loc, how, lv, more: [] });
    };
    for (const g of loc.gifts) add(g.sp, GIFT_LABEL[g.kind], giftLevel(g));
    const bySpecies = new Map<string, { min: number; max: number; how: Set<string> }>();
    for (const w of loc.wild) {
      const e = bySpecies.get(w.sp) ?? { min: w.min, max: w.max, how: new Set<string>() };
      e.min = Math.min(e.min, w.min);
      e.max = Math.max(e.max, w.max);
      e.how.add(METHOD_LABEL[w.method] ?? w.method);
      bySpecies.set(w.sp, e);
    }
    for (const [key, e] of bySpecies) add(key, [...e.how].join(", "), levelRange(e.min, e.max));
  });
  return [...seen.values()];
}

/** The last story place in docs order: the line between story and post-game. */
export function finalStoryLocation(locations: readonly ProgressionLocation[]): string | null {
  const story = [...locations].filter((l) => !l.postgame).sort((a, b) => a.n - b.n);
  return story.length ? story[story.length - 1].name : null;
}
