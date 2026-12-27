---
name: onboard-target
description: Bring a new Pokémon fan game onto Chris's Ruleset end to end — inspect it, run it vanilla on thor (Kirin), make it a dex Target in a Mac lab copy, pass the ability self-test, then ship the modded game to thor AND the PC (Sunshine + Moonlight) with backups, the dex, and Cocoon art. Use when Chris downloads a new fangame, says "set up X as a target", "apply our ruleset to X", "get X on thor/the PC", or "onboard X". Fan games (Pokémon Essentials) only for now; ROM hacks are not encoded yet.
argument-hint: "<path to the downloaded game>"
disable-model-invocation: true
---

# Onboard a Target (fan games)

Distilled from Pokémon Revival (2026-12-24, three sessions). Nova and Rejuvenation went the same
way. The runbooks hold the commands; this skill holds the **order, the gates, and the traps**.
Read the runbook named at each leg before you act on it.

| Source | What it covers |
|---|---|
| `mjolnir/docs/runbooks/29-add-an-essentials-game-to-thor.md` | The leg pattern: inspect, Kirin, stream, sync, dex |
| `mjolnir/docs/runbooks/30-nova-as-a-dex-target.md` | Lab copy, apply loop, hestia Target |
| `mjolnir/docs/runbooks/38-run-revival-on-kirin.md` | The latest full drive; copy its shape for the new game's runbook |
| `mjolnir/docs/runbooks/39-ssh-into-the-pc.md` | `ssh tower` (login `chris`, cmd shell) |
| `mjolnir/docs/runbooks/32-add-a-kirin-game-to-cocoon.md` | Home-screen tiles and art |

Paths are relative to `pokemon-hub/`. Run commands from inside each repo, `git pull` first, and
commit and push per repo after each leg.

## Standing rules (every leg)

- **Keep the download untouched.** Every edit happens in a copy.
- **Back up before you replace.** On each device, keep the vanilla file beside the new one as
  `*.vanilla`. Copy the save to `~/Backups/<game>-saves/` on the Mac. Never overwrite a device's save.
- **Device-only files stay put.** `998_ChrookedKirin` (controls, speed-up) is thor-only. The lab
  folder `998_ChrookedDexLab` and any `*.on` marker never leave the Mac.
- **Chris presses the buttons.** Injected gamepad input does not reach the game on thor.
- **Do not update Kirin to 0.4.0.** It moves saves and breaks the Nova sync.
- **Shared ports must keep every live Target working.** A port changed for the new game is
  unproven on Nova until Nova runs it.
- **Commands Chris pastes go in the brain page** (the runbook's mirror under
  `wiki/leisure/games/mjolnir/`), never in chat and never with a placeholder in them.
- **Name the device for every proof.** "Proven in the Mac lab" is not "proven on thor".

## Legs

Make a task list with one item per leg. Each gate needs proof before the next leg starts.

### Leg 0 — Inspect (Mac, read-only)

Follow runbook 29 Leg 0. Record:
- Runtime (`mkxp-z`?) and the **Essentials version**. 21.1 and 21.99 differ in method names and
  the Options row format, so the compat layer matters.
- **Where the code lives.** If it is packed in `Data/Scripts.rxdata`, our `998_*` folders do nothing
  until `scripts/essentials21_packed_loader.rb` is injected. If it is loose in `Data/Scripts/`, as
  in Nova, no loader is needed.
- Is `PBS/` present? Are display names translated? (Resolve by internal name, per `resolution.py`.)
- The save path on each OS: in the game folder on Kirin; `%APPDATA%\<Game.ini Title>` on Windows.
- **Canon diff: what the game changed from canon.** For an Essentials 21 game, run
  `.venv/bin/python scripts/essentials_collisions.py "<game folder>"` (read-only; `--limit 0` lists
  every row). It compares the game's `PBS/` to canon, the committed snapshot
  `ruleset/.base/1.11.2.json`, by internal name, and prints a markdown report: per species and
  form, changed typing, base stats, abilities and level-up learnset; per move, changed type,
  category, power, accuracy, PP and priority; plus species and moves new in the game and forms it
  could not match. A ⚠ marks a field the Ruleset also sets, where apply overwrites the game's
  version. Two things the script does not cover, so check them by hand:
  - **New mechanics:** statuses and code live in `Data/Scripts.rxdata`, not `PBS/` (Revival's
    built-in frostbite, next to the Ruleset's frostbite).
  - **Data the game left out:** canon data Ruleset entries depend on. *Example:* Revival lacked
    the Wind and Slicing move flags, which `scripts/essentials21_canon_flags.py` restores.

  Don't paste the report anywhere: it regenerates in seconds and goes stale when the snapshot
  moves. Show it to Chris, then **stop and ask** about every ⚠ group and every overlapping
  mechanic: keep the game's version, take the Ruleset's, or mix them (Revival's frostbite: keep the game's status and
  adopt its cure rule). These are his design calls. The answers become Target Overrides in
  `ruleset/targets/<game>/` or Ruleset edits. The game's runbook records only those decisions
  under Leg 0, next to the one command that regenerates the report.

Start `mjolnir/docs/runbooks/NN-run-<game>-on-kirin.md`, modelled on 38, and the game's section in
`mjolnir/TODO.md`.

### Leg 1 — Vanilla on thor

Runbook 29 Leg 1. Copy with tar over ssh, then compare file counts and a few MD5s. Chris adds it in
Kirin and boots it.
- **Controls are usually wrong** (Revival: B confirmed). Measure with Chris, then fix in
  `998_ChrookedKirin/` (pattern: `mjolnir/docs/files/revival_kirin_controls.rb`).
- **Gate (Chris, on thor):** after a full Kirin restart, A confirms, B backs out, the save loads,
  and `chrooked_load.log` shows `998_ChrookedKirin` loaded.

### Leg 2 — Target in the Mac lab

Runbook 30 and runbook 38 Leg 4.
1. Make the lab copy `~/Games/Pokemon Fan Games/<Game>-dexlab` and its `.app` (borrowed native
   mkxp-z; Wine has no OpenGL context).
2. Add `ruleset/targets/<game>/meta.yaml` and an apply script modelled on `scripts/revival_apply.sh`.
3. **Register the Target.** A namespace folder and an apply script do not make a Target: the
   script calls the CLI directly, and the dex never learns the game exists. Solar Eclipse
   shipped this way and had no `targets.json` row on any machine until 2026-12-27.
   - **Mac:** add a row to the repo's `targets.json` pointing at the lab copy, with
     `namespace: <game>`. Use the dex UI's Targets tab, or
     `TargetRegistry(Path("targets.json")).add(label=..., path=<lab folder>, engine="essentials", namespace="<game>")`
     from `chrooked_pokedex.web.targets`. `add` validates the path, so a typo fails loudly.
   - **hestia:** follow runbook 30's "Target on hestia's dex" section: stage the lab folder
     minus `Audio/` in `~/projects/<game>-game`, mount it in `docker-compose.yml` (committed),
     add the `targets.json` row there (no `sync` block), then `/deploy-dex`. Ask Chris before
     staging: it copies a few hundred MB onto hestia. If he skips it, say that the hestia dex
     has no row for this game.
   - **Check:** `curl -s localhost:8000/api/targets` (Mac, with `chrooked-pokedex ui` running)
     and `curl -s https://dex.hestia.chrooks.com/api/targets` each list the game with its
     `namespace`. `GET /api/targets/<id>/namespace` returns the slug.
4. Apply and compile. Read the applied / partial / blocked counts. Blocked megas and regional forms
   are expected.
5. Run the ability self-test (helpers: `.tasks/revival-target/`, gitignored, so this Mac only). Sort each failure as a
   **test-only gap** or a **real gap**, then fix the real ones in compat or the port. Target: all pass.
   - Engine bugs in the game itself get fixed in `998_ChrookedCompat` (Revival's `pbHasStatus?`).
     Say that the fix changes vanilla behavior too.
   - Whole AI-vs-AI battles segfault the borrowed Mac engine. Prove battles on a device instead.
6. Run `uv run pytest` for the affected areas. Compare the result with the known-failing baseline
   in the last handoff, not with zero.
7. A push under `src/chrooked_pokedex/` or `frontend/` owes `/deploy-dex`. Run it.
- **Gate (Mac lab):** the game has a `targets.json` row with its namespace (Mac, and hestia unless Chris skipped it), the apply script ends with N/N loaded and no compile error, and the self-test
  passes.

### Leg 3 — Modded on thor

Runbook 38 Leg 5.
1. Back up the save to the Mac, and each replaced `.dat` on thor as `.dat.vanilla`.
2. Copy the changed `Data/*.dat`, `998_ChrookedCompat/` and `998_ChrookedMods/` from the lab.
   Compare MD5s.
3. Chris fully closes Kirin (swipes it off recents) before each boot. Mods load only on a fresh boot.
- **Gate (Chris, on thor):** the save loads, a battle plays, **Options opens**, and the load log
  shows every folder N/N with no `errorlog.txt`.
- Traps already hit:
  - The Options crash came from a 21.99-only row format on 21.1.
  - No fast-forward made the game unplayable. Offer the thor speed-up
    (`mjolnir/docs/files/revival_kirin_speed.rb`) if the game lacks one.

### Leg 4 — Modded on the PC (Moonlight)

Runbook 38 Leg 6, over `ssh tower`.
1. Copy the **vanilla download** to `D:\Games\Pokemon FanGames\<Game>\`. Then back up and overlay
   the same files thor got, plus the loader `Scripts.rxdata` when the code is packed. Leave out
   `998_ChrookedKirin` and lab files. All MD5s must match the lab.
2. Seed the Windows save path from thor's save, after a Mac backup. From then on the two saves
   diverge; save sync is runbook 29 Leg 3, and Chris decides whether to do it.
3. Add a Sunshine entry with the same flags as Nova's (runbook 27). Back up `apps.json` first.
   PowerShell over ssh: scp a `.ps1` file and run it with `-File`; inline quoting through cmd fails.
- **Gate (Chris, streamed to thor):** the Moonlight tile boots the modded game, and the load log is
  clean.

### Leg 5 — Cocoon art

Runbook 32. Build the icons (Kirin and Moonlight badges), the logo, and the heroes (1920×1080 and
1920×620) with scripts modelled on `mjolnir/docs/files/revival_cocoon_icons.py` and
`revival_cocoon_hero.py` (run with `uv run -q --with pillow`). Copy them to thor's
`/sdcard/Pictures/Cocoon Art/` and compare MD5s. Chris makes the tiles and picks the art.

## Close

- The runbook is marked proven, with one gate line per device. The TODO item is checked.
- The brain mirror of each changed runbook is updated, and `wiki/log.md` gets an entry.
- **Done means shipped to thor AND the PC**, plus `/deploy-dex` when owed.
- Report what is still unproven. The usual open item is the other live Targets (Nova) running
  the shared ports this game changed. Offer a `/handoff` for proving them.

## ROM hacks

Not encoded yet. ROM hacks use the pokeemerald Applier, and they run on emulators instead of
Kirin and Sunshine. When the first one is onboarded, add its legs here as their own branch. Until
then, say so and work from `chrooked-pokedex/CLAUDE.md`.
