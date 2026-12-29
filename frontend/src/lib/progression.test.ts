import { describe, expect, it } from "vitest";
import type { ProgressionLocation, ProgressionMap } from "../types";
import {
  clampCamera,
  createMatcher,
  curveColumns,
  finalStoryLocation,
  levelColor,
  markerPositions,
  orderLabel,
  orderLocations,
  parseMapType,
  pathText,
  resolveSpecies,
  speciesLinkPatch,
  typePool,
  viewSummary,
  wildTables,
  zoomCamera,
} from "./progression";

function loc(partial: Partial<ProgressionLocation> & { n: number; name: string }): ProgressionLocation {
  return { pts: [], lvl: null, postgame: false, wild: [], trainers: [], bosses: [], gifts: [], ...partial };
}

const DATA: ProgressionMap = {
  version: 1,
  game: "Test",
  source: "fixture",
  has_docs_order: true,
  map: { w: 480, h: 320, tile: 16 },
  names: { THUNDERSTONE: "Thunder Stone" },
  species: {
    // The game says Normal; the Canon dex (live) says Electric/Normal.
    PIKA: { name: "Pika", chrooked_id: "pika", game_types: ["NORMAL"], evos: [["RAI", "Item", "THUNDERSTONE"]] },
    RAI: { name: "Rai", chrooked_id: "rai", game_types: ["NORMAL"], evos: [] },
    EGG: { name: "Egg", chrooked_id: "egg", game_types: ["NORMAL"], evos: [["CHICK", "Level", "12"]] },
    CHICK: { name: "Chick", chrooked_id: "chick", game_types: ["FIRE"], evos: [] },
    F00: { name: "F-00", chrooked_id: null, game_types: ["STEEL"], evos: [] },
  },
  locations: [
    loc({ n: 1, name: "Late Town", lvl: 30, pts: [[2, 2]], wild: [{ sp: "PIKA", method: "Land", min: 28, max: 30, weight: 30, area: "Late Town" }] }),
    loc({ n: 2, name: "Start", lvl: 3, pts: [[2, 2]], wild: [
      { sp: "EGG", method: "Land", min: 2, max: 3, weight: 60, area: "Start" },
      { sp: "EGG", method: "Land", min: 4, max: 5, weight: 20, area: "Start" },
      { sp: "PIKA", method: "Land", min: 3, max: 3, weight: 20, area: "Start" },
    ] }),
    loc({ n: 3, name: "Beyond", lvl: 5, postgame: true, gifts: [{ sp: "F00", kind: "gift", level: 70, area: "Lab" }] }),
  ],
};

const DEX = new Map<string, string[]>([
  ["pika", ["Electric", "Normal"]],
  ["rai", ["Electric"]],
  ["egg", ["Normal"]],
  ["chick", ["Fire"]],
]);

describe("resolveSpecies", () => {
  const S = resolveSpecies(DATA, DEX);
  it("takes live Canon types and flags where the game file differs", () => {
    expect(S.PIKA.types).toEqual(["Electric", "Normal"]);
    expect(S.PIKA.source).toBe("canon");
    expect(S.PIKA.gameDiffers).toBe(true);
    expect(S.EGG.gameDiffers).toBe(false);
  });
  it("falls back to game types when there is no chrooked_id or no dex row", () => {
    expect(S.F00).toMatchObject({ types: ["Steel"], source: "game" });
    const missing = resolveSpecies(DATA, new Map());
    expect(missing.PIKA).toMatchObject({ types: ["Normal"], source: "game", gameDiffers: false });
  });
});

describe("createMatcher", () => {
  const S = resolveSpecies(DATA, DEX);
  const m = createMatcher(S);
  it("filters by Canon type, not the game type", () => {
    expect(m.match("PIKA", "Electric").kind).toBe("direct");
    expect(createMatcher(resolveSpecies(DATA, new Map())).match("PIKA", "Electric").kind).toBe(null);
  });
  it("finds an evolution path into a type, with readable text", () => {
    const r = m.match("EGG", "Fire");
    expect(r.kind).toBe("evo");
    expect(pathText(DATA, r.path!)).toBe("→ Chick (Lv. 12)");
  });
  it("marks a species that evolves out of the type", () => {
    expect(m.match("PIKA", "Normal")).toEqual({ kind: "direct", loses: true });
  });
  it("rates a location by its best match", () => {
    expect(m.locMatch(DATA.locations[1], "Electric")).toBe("direct");
    expect(m.locMatch(DATA.locations[1], "Fire")).toBe("evo");
    expect(m.locMatch(DATA.locations[2], "Fire")).toBe(null);
  });
});

describe("orderLocations", () => {
  it("by level sorts story by level and keeps post-game last", () => {
    expect(orderLocations(DATA.locations, "level").map((l) => l.name)).toEqual(["Start", "Late Town", "Beyond"]);
  });
  it("docs order keeps the source order", () => {
    expect(orderLocations(DATA.locations, "docs").map((l) => l.n)).toEqual([1, 2, 3]);
  });
  it("names the last story place", () => {
    expect(finalStoryLocation(DATA.locations)).toBe("Start");
  });
});

describe("typePool", () => {
  it("lists each species at its first place in the order, counting the rest", () => {
    const m = createMatcher(resolveSpecies(DATA, DEX));
    const rows = typePool(orderLocations(DATA.locations, "level"), "Electric", m);
    expect(rows.map((r) => [r.key, r.step, r.loc.name, r.lv, r.more])).toEqual([
      ["PIKA", 1, "Start", "3", ["Late Town"]],
    ]);
  });
});

describe("typePool counting", () => {
  it("counts a place once when a species is both a gift and a wild slot there", () => {
    const L = [
      loc({ n: 1, name: "A", wild: [{ sp: "PIKA", method: "Land", min: 3, max: 3, weight: 1, area: "A" }],
        gifts: [{ sp: "PIKA", kind: "gift", level: 5, area: "A" }] }),
      loc({ n: 2, name: "B", wild: [{ sp: "PIKA", method: "Land", min: 9, max: 9, weight: 1, area: "B" }],
        gifts: [{ sp: "PIKA", kind: "gift", level: 9, area: "B" }] }),
    ];
    const rows = typePool(L, "Electric", createMatcher(resolveSpecies(DATA, DEX)));
    expect(rows[0].more).toEqual(["B"]);
  });
});

describe("wildTables", () => {
  it("merges slots per species and computes rates", () => {
    const [t] = wildTables(DATA.locations[1]);
    expect(t.label).toBe("Grass");
    expect(t.rows).toEqual([
      { sp: "EGG", min: 2, max: 5, rate: 80 },
      { sp: "PIKA", min: 3, max: 3, rate: 20 },
    ]);
  });
});

describe("map geometry", () => {
  it("nudges markers that share a tile", () => {
    const pos = markerPositions(DATA.locations.filter((l) => l.pts.length), 16);
    expect(pos.get("Late Town")).toEqual([40, 40]);
    expect(pos.get("Start")).toEqual([49, 31]);
  });
  it("clamps the camera to the map and the zoom range", () => {
    expect(clampCamera({ x: -50, y: 0, w: 2000, h: 1 }, 480, 320)).toEqual({ x: 0, y: 0, w: 480, h: 320 });
    const z = zoomCamera({ x: 0, y: 0, w: 480, h: 320 }, 100, 240, 160, 480, 320);
    expect(z.w).toBe(80);
  });
  it("ramps level colors and greys unknown levels", () => {
    expect(levelColor(0, 50)).toBe("rgb(44,140,138)");
    expect(levelColor(50, 50)).toBe("rgb(156,37,49)");
    expect(levelColor(null, 50)).toBe("#8a847a");
  });
});

describe("curveColumns and parseMapType", () => {
  it("summarises wild ranges", () => {
    expect(curveColumns(DATA.locations)[1].wild).toEqual({ lo: 2, hi: 5 });
  });
  it("parses the URL type param", () => {
    expect(parseMapType("fire")).toBe("Fire");
    expect(parseMapType("nope")).toBe(null);
    expect(parseMapType(null)).toBe(null);
  });
});

describe("speciesLinkPatch", () => {
  it("opens the dex profile on the map's Target backdrop", () => {
    expect(speciesLinkPatch("pikachu", "solar-eclipse")).toEqual({
      kind: "dex",
      selected: "pikachu",
      backdrop: "solar-eclipse",
      query: "",
    });
  });

  it("opens the base dex when no Target is bound to the namespace", () => {
    expect(speciesLinkPatch("pikachu", null).backdrop).toBeNull();
  });
});

describe("viewSummary", () => {
  it("names the order and 'All types' when no monotype is set", () => {
    expect(viewSummary("level", true, null)).toBe("By level · All types");
  });
  it("names the docs order and the active monotype", () => {
    expect(viewSummary("docs", true, "Dark")).toBe("Docs order · Dark");
  });
  it("falls back to the game's map order when the map has no docs order", () => {
    expect(viewSummary("docs", false, null)).toBe("Map order · All types");
    expect(orderLabel("docs", false)).toBe("Map order");
  });
});
