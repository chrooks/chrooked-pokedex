# One shared set of closed-game redesigns, not one per game

A closed game is a compiled game: its data can be patched, its code cannot, so custom abilities and moves never reach it. Species whose kit depends on one need a second design from canon content. Chris decided (2026-12-24, issue #129) that this design is made once and shared by every closed game. It lives in the committed namespace `ruleset/targets/closed/`, in the same species YAML shape as any Target Override. `closed` is the one namespace that names a group of Targets, not a single one. The intended read order for a closed Target is `base snapshot → base Override → closed → that Target's own namespace`.

## Considered Options

- **One shared set** (chosen): one decision per species. A game that lacks a move or ability gets a small exception in its own namespace.
- **One set per game**: every kit fits its game's exact roster, but the same decision is repeated per game, and no redesign candidate was in a registered closed game when this was decided.
- **A block inside the main species file**: rejected for the reason ADR 0002 gives. One file holds one entity's base truth.

## Consequences

- Rejuv, Nova and Africanvs never read `closed`. No apply reads it yet; composing it for closed Targets waits on #128 and the apply profile (#129).
- An entry is a whole kit: types, stats, learnset, and all three ability slots, each with its own replacement. The overlay merges slots one by one, so an unwritten slot would let the main design's custom ability back in; a slot left empty in the deck is written as the primary.
- Redesigns are drafted against canon moves and abilities at canon numbers. Whether a given game has them is checked at apply.
- A species without a closed entry keeps the closed game's own version.
