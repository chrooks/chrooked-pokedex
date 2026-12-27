# Essentials v19 harness assets

For Pokémon Essentials v19 games (first Target: Pokémon Solar Eclipse, v19.1 +
Elite Battle DX + Gen 8 Project, mkxp-z Ruby 3.0; mjolnir SE-6, runbook 40).

## v19 runs the v21 ports

There are no v19 ports of each mechanic. v19's battle engine is v21's one rename
earlier (`PokeBattle_Battler` for `Battle::Battler`, `BattleHandlers::DamageCalcUserAbility`
for `Battle::AbilityEffects::DamageCalcFromUser`), so one shim gives v19 the v21 names
and the Essentials 21 ports (`../essentials21-harness/`, plus the ones the dex
generates from a spec's `template:` block) run unchanged. A fix to a v21 port reaches
v19 with no second copy.

| Path | What | Installed as |
| --- | --- | --- |
| `compat/001_essentials19_v21_names.rb` | the shim: class names, the `Battle::AbilityEffects` tables bridged onto `BattleHandlers` (with argument adapters where v21 changed them), move flags as v21 names, the small 21.99 helpers | `Data/Scripts/998_ChrookedCompat/` |
| (generated) `002_move_flags.rb` | each Ruleset move's flags its `moves.txt` row lacks; one with a v19 letter (Pulse, Slicing, Wind, ...) also gets the letter, the rest (Kicking, Bone, ...) only the v21 name | `Data/Scripts/998_ChrookedCompat/` |
| `compat/003_essentials19_split_steps.rb` | the small methods 21.99 split out, which v19 runs inline: `pbEntryHazards`, `pbEORStatusProblemDamage`, `pbEOREffectDamage` (restated at load from the game's own `Scripts.rxdata` text), `pbCalcDamageMultipliersStatusConditions`, the airborne Ground check; inert v21 AI methods | `Data/Scripts/998_ChrookedCompat/` |
| (generated) `chrooked_zz_redux.rb` | Redux Mode, the one static mod on v19 (#138): `behavior/redux.py` `render_essentials19` | `Data/Scripts/998_ChrookedMods/` |
| `excluded.txt` | mechanics whose v21 port cannot run on v19; they ship DATA ONLY or keep the game's own version (now: frostbite) | — |
| `chrooked_<id>.rb` (now: chloroplast, quickfeet) | a v19 port of its own, which wins over the v21 one | `Data/Scripts/998_ChrookedMods/` |
| `lab/` | lab-only: the `$DEBUG` compile switch and the boot probe | `998_ChrookedDexLab/` |
| `selftest/011_selftest_v19.rb` | lab-only: what the v21 self-test needs on v19 (`$Trainer`, `GameStats`, scene and item stubs; FIGHT skipped) and the measures v19 answers another way (Solar Beam's single turn) | `998_ChrookedDexLab/`, by the self-test only |

## Commands

    scripts/solar_eclipse_apply.sh            # data tiers, shim, ports; boots the lab; fails on any port ERROR
    scripts/solar_eclipse_selftest.sh --all   # the v21 battle self-test on v19, scored per mechanic

`scripts/essentials19_behaviors.py` drives the v21 installer with a Resolution map
built from v19's flat-CSV PBS; `scripts/essentials19_score.py` scores the log with the
v21 harness checks, with the three type-effectiveness factors (Corrosion, Gastric
Snare, Soul-Sight) put back on v21's scale (v19 logs them 4 times larger).

## Redux Mode (static mod, #138)

The same Redux Mode Nova and Revival run (`../essentials21-harness/README.md`, "Redux
Mode"): an Options row, **Off by default**; when On, every battler on both sides has
all of its species' regular and hidden abilities at once. `scripts/essentials19_behaviors.py`
installs it as `chrooked_zz_redux.rb`, rendered for v19, unless
`ruleset/targets/solar-eclipse/mods.yaml` turns it off. The other v21 static mods (PC
Level All, the companion, ability resync) are v21 UI code and stay off v19.

Two parts differ from the v21 file; the battler code (the ability list, the held
GameData copy, `hasActiveAbility?`, `abilityName`) is shared:

- **The Options row.** v19 has no `MenuHandlers`. Solar Eclipse's pause menu (Voltseon's
  Pause Menu) and its load screen both open the game's own `PokemonOption_Scene`, whose
  `pbAddOnOptions` is v19's hook for extra rows, so the row is appended there: the last
  row before Control Settings and Exit. The game's `getDescriptionString` gives it its
  help text. The value lives on `$PokemonSystem`, which the save stores whole; a save from
  before the mod has none, which reads as Off.
- **The handler tables.** v19's engine triggers `BattleHandlers`' `AbilityHandlerHash`
  tables; the ports and the self-test trigger the shim's bridged
  `Battle::AbilityEffects` tables. Both are patched. Each runs the listed abilities'
  handlers in v21's space (through the bridge, so a merge rule such as SpeedCalc's
  THREAD reads the arguments it was written for); the engine's call goes back through
  the bridge's own adapter into v19's arguments.

Elite Battle DX's ability splash names the primary ability by itself; the v19 file
hands it the listed ability whose handler is running, as the v21 file does through
`abilityName`. The splash itself is unproven in the lab: the self-test's scene draws
no splash.

`scripts/solar_eclipse_selftest.sh redux` runs the v21 self-test's `redux` probe, plus
an Options probe (`selftest/011_selftest_v19.rb`) that opens the game's Options scene
with a `PokemonSystem` that never set the option and saves a screenshot of it
(`selftest-logs/chrooked-redux-options.png`). A static mod has no spec, so these lines
are its score:

    [chrooked:selftest] REDUX mode=0 ids=- primary=INTIMIDATE intimidate=-1 moxie=0 speed=100->100 result=PASS
    [chrooked:selftest] REDUX mode=1 ids=INTIMIDATE/QUICKFEET/MOXIE primary=INTIMIDATE intimidate=-1 moxie=1 speed=100->150 result=PASS
    [chrooked:selftest] REDUX options rows=32 row=31 values=Off/On shown=0 unset=true desc="Choose whether every Pokémon in battle has all of its species' abilities at once." shot=true result=PASS

Redux wraps every ability table's `trigger` whether it is On or not, so `--all` is its
regression proof.

## Rules

- A port that logs `ERROR` at load is never shipped: it can leave a wrapper half
  installed (Bone Breaker's broke every move's immunity check). List it in
  `excluded.txt` until the shim covers the name it needs or it has a v19 port.
- A shim entry gives v19 a v21 name. It must not change what v19 does for code that
  already calls the v19 name. Two deliberate exceptions, both in the Ruleset's
  direction: a Ruleset move's missing flags reach v19's own letter tests (so the
  game's Sharpness sees a Ruleset slicing move), and v19's flag tests answer true or
  false instead of the letter (same truth).
- A restated method (`pbOnActiveOne`, the game's `pbEndOfRoundPhase` body) is the
  game's own text with one step moved into a named method. Its anchors must match
  exactly once and the method must still be the one the game defined, else the split
  logs `ERROR` and changes nothing. No game code is copied into this repo.
- A v21 AI method v19's AI never calls (`rate_replacement_pokemon`,
  `pbPredictMoveFailure`) exists only so a port installs whole; the port's AI part
  does nothing on v19 (Order Taker, Phantom, Truant).
