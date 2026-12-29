import { describe, expect, it } from "vitest";
import { toSearch, withTabQuery, type ViewState } from "./useUrlState";

const at = (kind: ViewState["kind"], query: string) => ({ kind, query }) as ViewState;

describe("withTabQuery", () => {
  it("clears on tab switch and restores each tab's last query", () => {
    // Species: "blastoise" → Abilities: clear
    const toAbilities = withTabQuery(at("dex", "blastoise"), { kind: "abilities" });
    expect(toAbilities.query).toBe("");
    // Abilities: "torrent" → Species: "blastoise" comes back
    const toDex = withTabQuery(at("abilities", "torrent"), { kind: "dex" });
    expect(toDex.query).toBe("blastoise");
    // …and Abilities remembers "torrent" too
    expect(withTabQuery(at("dex", "blastoise"), { kind: "abilities" }).query).toBe("torrent");
  });

  it("leaves an explicit query and same-tab patches alone", () => {
    expect(withTabQuery(at("dex", "x"), { kind: "ledger", query: "goodra" }).query).toBe("goodra");
    expect(withTabQuery(at("dex", "x"), { selected: "goodra" })).toEqual({ selected: "goodra" });
  });
});

describe("toSearch (the URL a view state writes)", () => {
  const base = {
    kind: "targets", query: "", editedOnly: false, evoLine: false, caughtOnly: false,
    selected: null, detail: "panel", layout: "grid", filter: [], sort: [], hidden: [],
    backdrop: null, party: [], poolQuery: "", poolNewTypes: false, teamRedux: false,
    teamOffense: false, teamSuggest: false, makeover: null, makeoverStage: null,
    makeoverSelect: null, map: "solar-eclipse", mapLoc: "Route 1", mapType: null,
    mapOrder: "level",
  } as unknown as ViewState;

  it("writes a dex profile on a backdrop and drops the map params", () => {
    const s = toSearch({ ...base, kind: "dex", selected: "pikachu", backdrop: "solar-eclipse" }, "");
    const p = new URLSearchParams(s);
    expect(p.get("id")).toBe("pikachu");
    expect(p.get("backdrop")).toBe("solar-eclipse");
    expect(p.has("kind")).toBe(false);
    expect(p.has("map")).toBe(false);
    expect(p.has("mloc")).toBe(false);
  });

  it("keeps params it does not own", () => {
    const s = toSearch(base, "mfilter=abc&map=old");
    const p = new URLSearchParams(s);
    expect(p.get("mfilter")).toBe("abc");
    expect(p.get("map")).toBe("solar-eclipse");
  });
});
