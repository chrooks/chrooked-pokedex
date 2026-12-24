import { describe, expect, it } from "vitest";
import {
  addRow, editCount, editRow, groupOf, kitProblem, nextIn, removeRow, rosterMap, toDraft, toKit, whatBroke,
  type Kit, type Redesign,
} from "./redesign";

const kit: Kit = {
  ability: "Levitate",
  stats: { hp: 65, atk: 80, def: 60, spa: 135, spd: 80, spe: 120 },
  learnset: [{ level: 1, move: "Hypnosis" }, { level: 26, move: "Hex" }],
};
const mon = (id: string, state: Redesign["state"], over: Partial<Redesign> = {}): Redesign => ({
  id, name: id, state, lost: [], broken_moves: [], attack_count: 0, today: null, directions: [], choice: null,
  built: null, kit: null, hand: { ability: false, stats: [], moves: [], removed: [] }, left_as_is: false,
  error: null, ...over,
});

describe("queue", () => {
  const items = [mon("a", "pick"), mon("b", "pick"), mon("c", "drafting"), mon("d", "queued")];
  it("shows a held pick as building", () => {
    expect(groupOf(items[0], new Set(["a"]))).toBe("building");
    expect(groupOf(items[0], new Set())).toBe("pick");
    expect(groupOf(items[3], new Set())).toBe("pick");
  });
  it("moves to the next mon in the group, and to nothing when it is empty", () => {
    expect(nextIn(items, "pick", "a", new Set(["a"]))).toBe("b");
    expect(nextIn([items[0], items[2]], "pick", "a", new Set(["a"]))).toBeNull();
  });
  it("names what broke", () => {
    const item = mon("g", "pick", { lost: ["Medium", "Vampiric"], broken_moves: ["Lick"], attack_count: 22 });
    expect(whatBroke(item)).toBe(
      "Medium and Vampiric do not work in closed games. 1 of 22 attacks are lost or weaker.",
    );
  });
});

describe("kit draft", () => {
  const moves = rosterMap(["Hypnosis", "Hex", "Dark Pulse"]);
  const abilities = rosterMap(["Levitate"]);
  it("round-trips without counting an edit", () => {
    expect(toKit(toDraft(kit))).toEqual(kit);
    expect(editCount(toDraft(kit), kit)).toBe(0);
  });
  it("re-sorts on a level change and counts a moved move once", () => {
    const next = editRow(toDraft(kit), 0, { level: 40 });
    expect(next.learnset.map((r) => r.move)).toEqual(["Hex", "Hypnosis"]);
    expect(editCount(next, kit)).toBe(1);
    expect(editCount(editRow(toDraft(kit), 0, { move: "Dark Pulse" }), kit)).toBe(1);
  });
  it("blocks an unknown or empty name, then clears", () => {
    const added = addRow(toDraft(kit));
    expect(kitProblem(added.draft, moves, abilities)).toBe("Fix the marked move first");
    expect(kitProblem(editRow(added.draft, added.key, { move: "dark pulse" }), moves, abilities)).toBeNull();
    expect(kitProblem({ ...toDraft(kit), ability: "Medium" }, moves, abilities)).toBe("Fix the marked ability first");
    expect(kitProblem(removeRow(removeRow(toDraft(kit), 0), 1), moves, abilities)).toBe("Add at least one move");
  });
});
