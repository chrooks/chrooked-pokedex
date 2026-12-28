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
| (generated) `chrooked_zz_redux.rb` | Redux Mode, a static mod (#138): `behavior/redux.py` `render_essentials19` | `Data/Scripts/998_ChrookedMods/` |
| (generated) `chrooked_zz_type_lure.rb` | Type Lure, a static mod (#141): `behavior/type_lure.py` `render_essentials19` | `Data/Scripts/998_ChrookedMods/` |
| `chrooked_zz_run.rb` | B-to-Run, a hand-written static mod (#139) | `Data/Scripts/998_ChrookedMods/` |
| `chrooked_zz_pclevelall.rb` | Level Up All, a hand-written static mod (#140) | `Data/Scripts/998_ChrookedMods/` |
| `excluded.txt` | mechanics whose v21 port cannot run on v19; they ship DATA ONLY or keep the game's own version (now: frostbite) | — |
| `chrooked_<id>.rb` (now: chloroplast, quickfeet) | a v19 port of its own, which wins over the v21 one | `Data/Scripts/998_ChrookedMods/` |
| `lab/` | lab-only: the `$DEBUG` compile switch and the boot probe | `998_ChrookedDexLab/` |
| `selftest/013_selftest_type_lure.rb` | lab-only: the `type_lure` probe (Type Lure, #141) | `998_ChrookedDexLab/`, by the self-test only |
| `selftest/012_selftest_run.rb` | lab-only: the `run` probe (B-to-Run, #139) | `998_ChrookedDexLab/`, by the self-test only |
| `selftest/014_selftest_pclevelall.rb` | lab-only: the `pclevelall` probe (Level Up All, #140) | `998_ChrookedDexLab/`, by the self-test only |
| `selftest/015_selftest_aicrit.rb` | lab-only: the `aicrit` probe (the AI's damage estimate runs v21 crit handlers with its move; Night Stalker crashed there) | `998_ChrookedDexLab/`, by the self-test only |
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
`ruleset/targets/solar-eclipse/mods.yaml` turns it off. The other v21 static mods (the
companion, ability resync) are v21 UI code and stay off v19; PC Level All has its own
v19 port (Level Up All, below).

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

## B-to-Run (static mod, #139)

Rejuvenation's B-to-Run (`../rejuv-harness/chrooked_zz_run.rb`) on Solar Eclipse, always
on (no Options row), unless `ruleset/targets/solar-eclipse/mods.yaml` turns off `run`.
B on the first battler in a wild battle returns Run (command id 3, also the Safari
Zone's Run). A trainer battle's B does nothing and the second battler's B cancels, as
before. The "got away" message closes by itself.

- **The seam** is Elite Battle DX's `PokeBattle_Scene#pbCommandMenuEx` (`Battle UI/UI
  Command.rb`), overridden whole because its loop reads B inline. Re-sync it if EBDX
  changes that method.
- **The message:** v19's `pbRun` shows it through the scene's `pbDisplayPausedMessage`,
  which the mod wraps. The flag is used up by the first paused message, so the next
  battle's intro, shown before any command menu opens, still waits.
- **Why hand-written:** nothing in it comes from the Ruleset, so it is a harness file
  like Nova's `chrooked_zz_*.rb`, not a generator.

`scripts/solar_eclipse_selftest.sh run` drives the loaded method with scripted keys and
escapes through the game's `pbRun`; the scene draws nothing, so the look and sound are
proven only on a device:

    [chrooked:selftest] RUN wild=3 se=true flag=true cleared=true trainer=0 second=-1 partner_switched=0 pbRun=1 escape_message=closes_itself next_message=waits method=chrooked_zz_run.rb result=PASS

## Type Lure (static mod, #141)

An Options row, **Off by default**: pick one of the 18 types and wild Pokémon are only
that type, where the area has any. `scripts/essentials19_behaviors.py` installs it as
`chrooked_zz_type_lure.rb` unless `ruleset/targets/solar-eclipse/mods.yaml` turns off
`type_lure`. v19 only.

- **The seam** is `PokemonEncounters#choose_wild_pokemon`, behind grass, cave, surf, rods,
  Honey, Rock Smash and Headbutt. The live method is the v19.1 Hotfixes plugin's
  redefinition; the loader runs after plugins, so the alias wraps that one.
- **The filter** is always on while a type is chosen (not Static's 50%). A filtered copy
  of the area's table stands in for the one call and the stored table is put back.
  Static and Magnet Pull still roll, inside the lured list.
- **No match:** an area with none of the type keeps its normal encounters, silently.
- **Not filtered:** the DexNav (PokéSearch) builds its own battles.
- **The Options row** is an `EnumOption2`, which draws only the chosen value (19 values do
  not fit in one row). It follows Redux Mode's row. The value is the type's 1-based place
  in the A-Z list on `$PokemonSystem`; a save from before the mod reads as Off.

`scripts/solar_eclipse_selftest.sh type_lure` picks from hand-made tables and opens the
Options scene (`selftest-logs/chrooked-type-lure-options.png`):

    [chrooked:selftest] TYPE_LURE ac1 unset=true mode=0 picks=300 species=PIDGEY/RATTATA/SPIRITOMB/POOCHYENA non_dark=208 table_kept=true result=PASS
    [chrooked:selftest] TYPE_LURE ac2 mode=2 picks=300 species=SPIRITOMB/POOCHYENA all_dark=true static_lead_all_dark=true table_kept=true result=PASS
    [chrooked:selftest] TYPE_LURE ac3 mode=2 picks=300 species=PIDGEY/RATTATA/CATERPIE table_kept=true result=PASS
    [chrooked:selftest] TYPE_LURE ac4 modes_kept=19/19 result=PASS
    [chrooked:selftest] TYPE_LURE ac5 rows=33 row=32 values=19:Off/Bug/Dark/.../Water sorted=true shown=0 unset=true desc="Wild Pokémon are only the chosen type, where this area has any. Off by default." shot=true result=PASS

## Level Up All (static mod, #140)

Nova's PC Level All (`../essentials21-harness/chrooked_zz_pclevelall.rb`) on Solar
Eclipse, with Rejuvenation's "Level cap" choice back. Always on (no Options row), unless
`ruleset/targets/solar-eclipse/mods.yaml` turns off `pclevelall`.

- **Entries:** "Level up all" (party + every box) in the PC menu, before "Turn Off";
  "Level up party" (party only) in the party screen's per-Pokémon menu, before "Cancel".
- **Target:** "Level cap (Lv. N)" is `LevelCap.current(true, true)`, the badge cap Peti's
  Trainer Card reads (shown even with the forced-cap switch off; 100 post-game);
  "Highest level (Lv. M)" is the top non-egg level in the set; "Pick a level" is a number
  picker, 1 to the larger of the two. Cancel anywhere changes nothing.
- **Rules:** never lowers a level; eggs, shadow mons and mons at or above the target are
  skipped. "Ask for each" / "Skip them all" for new moves. Evolution is silent (no
  scene); one message list, six lines each, names who became what.
- **The PC seam:** SE's `pbPokeCenterPC` calls `pbStoragePCMenu` directly (the
  `PokemonPCList` loop is commented out), and that menu is one inline `pbMessage` call.
  The mod marks `pbStoragePCMenu` open and wraps `pbMessage` for that exact four-entry
  list; nothing of the game's method is copied. Re-check if SE changes the list.
- **The party seam:** `PokemonPartyScreen#pbPokemonScreen` builds its list inline and shows
  it with `@scene.pbShowCommands`. The mod marks the screen open and wraps
  `PokemonParty_Scene#pbShowCommands` for the list that starts with "Summary".
- **Not reached:** the Trainer PC (`pbTrainerPCMenu`: items and mail only), the Bag
  screen's party panel (its own `PokemonBag_Scene`), and Pokeventures' Box Link (opens the
  storage screen directly).
- **Gotcha:** v19's `ChooseNumberParams#setMaxDigits` replaces the range with 0..99, so the
  picker sets only `setRange`.

`scripts/solar_eclipse_selftest.sh pclevelall` opens the game's own PC menu and party
screen through the mod, with message boxes and the party scene's command window
answering from a script, at 3 badges (cap 48). The look is proven only on a device:

    [chrooked:selftest] PCLEVELALL pc menu=Organize Boxes/Withdraw Pokémon/Deposit Pokémon/Level up all/Turn Off reopened=true mapped=0,1,2,3,-1 cap=48 choices=Level cap (Lv. 48)/Highest level (Lv. 60)/Pick a level/Cancel levels=48,1,60,10,48,48 charmander=CHARIZARD everstone=CHARMANDER move_messages=0 summary="Raised 3 Pokémon to Lv. 48. 1 evolved." evolved="Charmander: Charmander → Charizard" result=PASS
    [chrooked:selftest] PCLEVELALL party menu=Summary/Debug/Switch/Rename/Item/Level up party/Cancel levels=30,30,30,5 learned=SCRATCH/FLAMECHARGE/WINGATTACK/DRAGONBREATH expected=FLAMECHARGE full_kept=true forget_prompts=12 learner=CHARMELEON full=IVYSAUR refreshed=1 result=PASS
    [chrooked:selftest] PCLEVELALL pick range=1..48 levels=25,40 cancel_kept=true above=50 above_messages=1 postgame_cap=100 result=PASS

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
