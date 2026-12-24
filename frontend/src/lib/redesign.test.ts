import { describe, expect, it } from "vitest";
import {
  addRow, alignMoves, editCount, editRow, groupOf, kitProblem, nextIn, putAbility, removeRow, rosterMap, toDraft, toKit, whatBroke,
  type Kit, type Redesign,
} from "./redesign";

const kit: Kit = {
  abilities: { primary: "Levitate", secondary: "Cursed Body", hidden: null },
  stats: { hp: 65, atk: 80, def: 60, spa: 135, spd: 80, spe: 120 },
  learnset: [{ level: 1, move: "Hypnosis" }, { level: 26, move: "Hex" }],
};
const mon = (id: string, state: Redesign["state"], over: Partial<Redesign> = {}): Redesign => ({
  id, name: id, state, lost: [], broken_moves: [], attack_count: 0, today: null, directions: [], choice: null, ability_options: [],
  built: null, kit: null, hand: { abilities: [], stats: [], moves: [], removed: [] }, left_as_is: false,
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

it("lines moves up: same move together, near levels facing, the rest alone", () => {
  const row = (level: number, move: string) => ({ level, move });
  const lines = alignMoves(
    [row(0, "Shadow Ball"), row(1, "Confuse Ray"), row(1, "Hypnosis"), row(14, "Smog"), row(30, "Hex")],
    [row(0, "Shadow Ball"), row(1, "Hypnosis"), row(16, "Lick"), row(26, "Hex"), row(60, "Knock Off")],
  );
  expect(lines.map(([a, b]) => [a?.move, b?.move])).toEqual([
    ["Shadow Ball", "Shadow Ball"], ["Confuse Ray", undefined], ["Hypnosis", "Hypnosis"],
    ["Smog", "Lick"], ["Hex", "Hex"], [undefined, "Knock Off"],
  ]);
});

it("puts an ability in a slot, trading places when it is already used", () => {
  const slots = { primary: "A", secondary: "B", hidden: null };
  expect(putAbility(slots, "hidden", "C")).toEqual({ primary: "A", secondary: "B", hidden: "C" });
  expect(putAbility(slots, "primary", "B")).toEqual({ primary: "B", secondary: "A", hidden: null });
});

describe("kit draft", () => {
  const moves = rosterMap(["Hypnosis", "Hex", "Dark Pulse"]);
  const abilities = rosterMap(["Levitate", "Cursed Body"]);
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
    for (const secondary of ["Medium", "Levitate"]) {
      const next = { ...toDraft(kit), abilities: { ...kit.abilities, secondary } }; // unknown, then used twice
      expect(kitProblem(next, moves, abilities)).toBe("Fix the marked ability first");
      expect(editCount(next, kit)).toBe(1);
    }
    expect(kitProblem(removeRow(removeRow(toDraft(kit), 0), 1), moves, abilities)).toBe("Add at least one move");
  });
});
