/* The closed-game redesign deck (#129): its API calls and the pure rules the
   screen runs on. Server side: src/chrooked_pokedex/web/redesign.py. */

import { getJson, sendJson } from "../api";
import type { StatKey } from "./format";

export type RedesignState = "queued" | "drafting" | "pick" | "building" | "ready" | "done";

export interface KitRow {
  level: number;
  move: string;
}
export const SLOTS = ["primary", "secondary", "hidden"] as const;
export type Slot = (typeof SLOTS)[number];
/** Only the primary must be filled. An empty slot is saved as the primary. */
export type Slots = Record<Slot, string | null>;

export interface Kit {
  abilities: Slots;
  stats: Record<StatKey, number>;
  learnset: KitRow[];
}
export interface Hand {
  abilities: Slot[];
  stats: StatKey[];
  moves: string[];
  removed: string[];
}
export interface Direction {
  headline: string;
  abilities: Slots;
  stats: Record<StatKey, number>;
  keeps: string;
  gives_up: string;
}
/** A runner-up ability the model argued for. The designer can drop it in any slot. */
export interface AbilityOption {
  name: string;
  slot: Slot;
  why: string;
  but: string;
}
/** What a move is in one game. `today` rows carry the main design's numbers, the roster closed games'. */
export interface MoveFacts {
  type: string | null;
  category: string;
  power: number | null;
}
export interface Today {
  types: string[];
  stats: Record<StatKey, number>;
  abilities: { slot: Slot; name: string; description: string; custom: boolean }[];
  learnset: (KitRow & MoveFacts & { custom: boolean; broken: boolean })[];
}
export interface Redesign {
  id: string;
  name: string;
  state: RedesignState;
  lost: string[];
  broken_moves: string[];
  attack_count: number;
  today: Today | null;
  directions: Direction[];
  choice: Direction | null;
  ability_options: AbilityOption[];
  built: Kit | null;
  kit: Kit | null;
  hand: Hand;
  left_as_is: boolean;
  error: string | null;
}
export interface Roster {
  moves: ({ name: string } & MoveFacts)[];
  abilities: { name: string; description: string }[];
}

const at = (id: string, step: string) => `/api/redesign/${encodeURIComponent(id)}${step}`;
// `silent`: a redesign never changes what the dex shows, so no reader refetches.
const post = (id: string, step: string, body?: unknown) =>
  sendJson<Redesign>("POST", at(id, step), body, { silent: true });

export const redesignApi = {
  queue: (signal?: AbortSignal) => getJson<Redesign[]>("/api/redesign", signal),
  roster: (signal?: AbortSignal) => getJson<Roster>("/api/redesign/roster", signal),
  draft: (id: string) => post(id, ""),
  confirm: (id: string, kit: Kit) => post(id, "/confirm", { kit }),
  moreAbilities: (id: string) => post(id, "/abilities"),
  reset: (id: string) => post(id, "/reset"),
  skip: (id: string) => post(id, "/skip"),
  leave: (id: string) => post(id, "/leave"),
  reopen: (id: string) => post(id, "/reopen"),
  saveKit: (id: string, kit: Kit) =>
    sendJson<Redesign>("PUT", at(id, "/kit"), kit, { silent: true }),
};

/** A pick or a text change. Held in the browser for UNDO_MS before it is sent. */
export interface Send {
  id: string;
  name: string;
  step: "/pick" | "/change";
  body: { direction?: number; words?: string; kit?: Kit };
}

export const UNDO_MS = 5000;

/** `keepalive` lets the request outlive the page: closing the tab during the hold
    must not lose the pick. */
export async function sendBuild(send: Send): Promise<void> {
  const response = await fetch(at(send.id, send.step), {
    method: "POST",
    keepalive: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(send.body),
  });
  if (!response.ok) {
    const detail = ((await response.json().catch(() => null)) as { detail?: unknown } | null)?.detail;
    throw new Error(typeof detail === "string" ? detail : `The server answered ${response.status}.`);
  }
}

export type GroupKey = "ready" | "pick" | "building" | "done";

export const GROUPS: readonly { key: GroupKey; label: string }[] = [
  { key: "ready", label: "Ready to check" },
  { key: "pick", label: "Pick a direction" },
  { key: "building", label: "Building" },
  { key: "done", label: "Done" },
];

/** Where a mon sits in the queue. A held or just-sent pick (`waiting`) already reads as building, and a mon
    with no directions yet waits under Pick, where its retry button is. */
export function groupOf(item: Redesign, waiting: ReadonlySet<string>): GroupKey {
  if (waiting.has(item.id) || item.state === "drafting" || item.state === "building") return "building";
  return item.state === "queued" ? "pick" : item.state;
}

/** The next mon after `id` leaves `group`, or null when the group is empty. */
export function nextIn(items: Redesign[], group: GroupKey, id: string, waiting: ReadonlySet<string>): string | null {
  return items.find((i) => i.id !== id && groupOf(i, waiting) === group)?.id ?? null;
}

/** One line on what broke. The count comes from the server's move data. */
export function whatBroke(item: Redesign): string {
  if (item.lost.length === 0) return "";
  const names =
    item.lost.length === 1
      ? item.lost[0]
      : `${item.lost.slice(0, -1).join(", ")} and ${item.lost[item.lost.length - 1]}`;
  const verb = item.lost.length === 1 ? "does" : "do";
  return `${names} ${verb} not work in closed games. ${item.broken_moves.length} of ${item.attack_count} attacks are lost or weaker.`;
}

/** A kit being edited: rows carry an id so React keeps focus while levels re-sort. */
export interface DraftRow extends KitRow {
  key: number;
}
export interface Draft extends Omit<Kit, "learnset"> {
  learnset: DraftRow[];
}

const byLevel = <T extends KitRow>(rows: T[]): T[] => [...rows].sort((a, b) => a.level - b.level);

export function toDraft(kit: Kit): Draft {
  return { ...kit, learnset: kit.learnset.map((row, key) => ({ ...row, key })) };
}

export function toKit(draft: Draft): Kit {
  return { ...draft, learnset: draft.learnset.map(({ level, move }) => ({ level, move })) };
}

export function editRow(draft: Draft, key: number, patch: Partial<KitRow>): Draft {
  return {
    ...draft,
    learnset: byLevel(draft.learnset.map((row) => (row.key === key ? { ...row, ...patch } : row))),
  };
}

export function removeRow(draft: Draft, key: number): Draft {
  return { ...draft, learnset: draft.learnset.filter((row) => row.key !== key) };
}

export function addRow(draft: Draft): { draft: Draft; key: number } {
  const key = Math.max(-1, ...draft.learnset.map((row) => row.key)) + 1;
  const last = Math.max(1, ...draft.learnset.map((row) => row.level));
  return {
    key,
    draft: { ...draft, learnset: [...draft.learnset, { key, move: "", level: Math.min(100, last + 2) }] },
  };
}

/** A name in the roster's own casing, or null when closed games do not have it. */
export function inRoster(name: string, names: ReadonlyMap<string, string>): string | null {
  return names.get(name.trim().toLowerCase()) ?? null;
}

export function rosterMap(names: string[]): Map<string, string> {
  return new Map(names.map((name) => [name.toLowerCase(), name]));
}

/** Put `name` in `slot`. When another slot holds it already, the two trade places. */
export function putAbility(slots: Slots, slot: Slot, name: string): Slots {
  const from = SLOTS.find((other) => slots[other] === name);
  return { ...slots, ...(from === undefined ? {} : { [from]: slots[slot] }), [slot]: name };
}

/** Level gap at which two different moves stop sharing a line. */
const PAIR_LEVELS = 6;

/** Line two level-sorted move lists up: the same move shares a line, a move near the
    level of another faces it, and the rest face a blank. Order never changes. */
export function alignMoves<A extends KitRow, B extends KitRow>(left: A[], right: B[]): [A | null, B | null][] {
  const SAME = -1000;
  const cost = Array.from({ length: left.length + 1 }, () => new Array<number>(right.length + 1).fill(0));
  const pair = (i: number, j: number) =>
    (left[i].move === right[j].move ? SAME : Math.abs(left[i].level - right[j].level)) + cost[i + 1][j + 1];
  const alone = PAIR_LEVELS / 2;
  for (let i = left.length; i >= 0; i--)
    for (let j = right.length; j >= 0; j--) {
      if (i === left.length && j === right.length) continue;
      cost[i][j] = Math.min(
        i < left.length && j < right.length ? pair(i, j) : Infinity,
        i < left.length ? alone + cost[i + 1][j] : Infinity,
        j < right.length ? alone + cost[i][j + 1] : Infinity,
      );
    }
  const lines: [A | null, B | null][] = [];
  let i = 0;
  let j = 0;
  while (i < left.length || j < right.length) {
    if (i < left.length && j < right.length && cost[i][j] === pair(i, j)) lines.push([left[i++], right[j++]]);
    else if (i < left.length && cost[i][j] === alone + cost[i + 1][j]) lines.push([left[i++], null]);
    else lines.push([null, right[j++]]);
  }
  return lines;
}

/** What is wrong with one ability slot, or null. */
export function slotProblem(slots: Slots, slot: Slot, abilities: ReadonlyMap<string, string>): string | null {
  const name = slots[slot];
  if (name === null || name === "") return slot === "primary" ? "needs an ability" : null;
  if (inRoster(name, abilities) === null) return "not in closed games";
  return SLOTS.some((other) => other !== slot && slots[other] === name) ? "used twice" : null;
}

/** Why the kit cannot be saved yet, or null. */
export function kitProblem(
  draft: Draft,
  moves: ReadonlyMap<string, string>,
  abilities: ReadonlyMap<string, string>,
): string | null {
  if (SLOTS.some((slot) => slotProblem(draft.abilities, slot, abilities) !== null)) return "Fix the marked ability first";
  if (draft.learnset.length === 0) return "Add at least one move";
  return draft.learnset.some((row) => inRoster(row.move, moves) === null)
    ? "Fix the marked move first"
    : null;
}

/** How many things differ from the machine's kit: what "Undo my edits" will undo. */
export function editCount(draft: Draft, built: Kit): number {
  const rows = (kit: { learnset: KitRow[] }) => new Set(kit.learnset.map((r) => `${r.level} ${r.move}`));
  const now = rows(draft);
  const before = rows(built);
  // A swap or a level change leaves one row on each side, and is one edit.
  const added = draft.learnset.filter((r) => !before.has(`${r.level} ${r.move}`)).length;
  const removed = built.learnset.filter((r) => !now.has(`${r.level} ${r.move}`)).length;
  const stats = (Object.keys(built.stats) as StatKey[]).filter((k) => draft.stats[k] !== built.stats[k]);
  return Math.max(added, removed) + stats.length + SLOTS.filter((slot) => draft.abilities[slot] !== built.abilities[slot]).length;
}
