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
| (generated) `002_move_flags.rb` | the Ruleset's move flags v19 has no letter for (Kicking, Hammer, Piercing, Wing, Bone) | `Data/Scripts/998_ChrookedCompat/` |
| `excluded.txt` | mechanics whose v21 port cannot run on v19; they ship DATA ONLY | — |
| `chrooked_<id>.rb` (none yet) | a v19 port of its own, which wins over the v21 one | `Data/Scripts/998_ChrookedMods/` |
| `lab/` | lab-only: the `$DEBUG` compile switch and the boot probe | `998_ChrookedDexLab/` |
| `selftest/011_selftest_v19.rb` | lab-only: what the v21 self-test needs on v19 (`$Trainer`, `GameStats`, scene stubs; FIGHT skipped) | `998_ChrookedDexLab/`, by the self-test only |

## Commands

    scripts/solar_eclipse_apply.sh            # data tiers, shim, ports; boots the lab; fails on any port ERROR
    scripts/solar_eclipse_selftest.sh --all   # the v21 battle self-test on v19, scored per mechanic

`scripts/essentials19_behaviors.py` drives the v21 installer with a Resolution map
built from v19's flat-CSV PBS; `scripts/essentials19_score.py` scores the log with the
v21 harness checks.

## Rules

- A port that logs `ERROR` at load is never shipped: it can leave a wrapper half
  installed (Bone Breaker's broke every move's immunity check). List it in
  `excluded.txt` until the shim covers the name it needs or it has a v19 port.
- A shim entry gives v19 a v21 name. It must not change what v19 does for code that
  already calls the v19 name.
