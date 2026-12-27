/* The selected location: typical level and caps, story bosses, gifts/trades/
   statics, wild tables per method, trainers, and later visits — each species
   row tinted by the type filter. Ported from the template's renderLoc. */

import type { ProgressionBoss, ProgressionLocation } from "../../types";
import {
  displayName,
  GIFT_LABEL,
  giftLevel,
  levelColor,
  levelRange,
  locationFacts,
  maxLv,
  wildTables,
} from "../../lib/progression";
import { useProgression } from "./context";
import { SpeciesCell, useRowClass } from "./SpeciesCell";

type Props = {
  loc: ProgressionLocation | null;
  step: number;
  maxLevel: number;
};

function BossRow({ boss }: { boss: ProgressionBoss }) {
  const gym = boss.kind === "Gym";
  return (
    <div className="pm-boss">
      <div>
        <span className="pm-boss__who">{boss.name}</span> <span className="pm-note">{boss.cls}</span>
        <span className={`pm-pill${gym ? " pm-pill--gym" : ""}${boss.late ? " pm-pill--late" : ""}`}>
          {boss.kind}
          {boss.late ? " · later/rematch" : ""}
        </span>
      </div>
      <div className="pm-r">ace Lv. {maxLv(boss)}</div>
      <div className="pm-boss__party">
        {boss.party.map((p, j) => `${p} ${boss.levels[j]}`).join(" · ")}
      </div>
    </div>
  );
}

export function LocationPanel({ loc, step, maxLevel }: Props) {
  const { data } = useProgression();
  const rowClass = useRowClass();
  if (!loc) {
    return <p className="pm-empty">Pick a numbered dot on the map or a column in the level curve.</p>;
  }
  const f = locationFacts(loc);
  const facts = [
    loc.lvl ? `Typical level ~${loc.lvl}` : "No wild or trainer levels",
    f.wildLo != null && f.wildHi != null ? `wild Lv. ${f.wildLo}–${f.wildHi}` : null,
    loc.trainers.length ? `${loc.trainers.length} trainers` : null,
    f.nextCap != null ? `next cap Lv. ${f.nextCap}` : null,
  ].filter(Boolean);
  const isBare = !f.storyBosses.length && !loc.gifts.length && !loc.wild.length && !loc.trainers.length;

  return (
    <div id="progression-location" data-loc={loc.name}>
      <div className="pm-loc-head">
        <span className="pm-num" style={{ background: levelColor(loc.lvl, maxLevel) }}>
          {step}
        </span>
        <h3 id="progression-location-heading">{loc.name}</h3>
        {loc.postgame && <span className="pm-pill pm-pill--late">post-game</span>}
      </div>
      <div className="pm-facts">{facts.join(" · ")}</div>

      {f.storyBosses.length > 0 && (
        <section className="pm-block">
          <h4>Bosses</h4>
          {f.storyBosses.map((b, i) => (
            <BossRow key={`${b.name}-${i}`} boss={b} />
          ))}
        </section>
      )}

      {loc.gifts.length > 0 && (
        <section className="pm-block">
          <h4>Gifts, trades, static encounters</h4>
          <table className="pm-table">
            <thead>
              <tr>
                <th>Pokémon</th>
                <th>How</th>
                <th className="pm-r">Lv.</th>
              </tr>
            </thead>
            <tbody>
              {loc.gifts.map((g, i) => (
                <tr key={`${g.sp}-${g.kind}-${i}`} className={rowClass(g.sp)}>
                  <td>
                    <SpeciesCell spKey={g.sp} />
                  </td>
                  <td>
                    {GIFT_LABEL[g.kind]}
                    <div className="pm-note">{g.area}</div>
                  </td>
                  <td className="pm-r">{giftLevel(g)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {loc.wild.length > 0 && (
        <section className="pm-block">
          <h4>Wild Pokémon</h4>
          {wildTables(loc).map((t) => (
            <table className="pm-table pm-table--wild" key={t.label}>
              <thead>
                <tr>
                  <th>{t.label}</th>
                  <th className="pm-r">Lv.</th>
                  <th className="pm-r">Rate</th>
                </tr>
              </thead>
              <tbody>
                {t.rows.map((w) => (
                  <tr key={w.sp} className={rowClass(w.sp)}>
                    <td>
                      <SpeciesCell spKey={w.sp} />
                    </td>
                    <td className="pm-r">{levelRange(w.min, w.max)}</td>
                    <td className="pm-r">{w.rate}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        </section>
      )}

      {loc.trainers.length > 0 && (
        <section className="pm-block">
          <details>
            <summary>Trainers ({loc.trainers.length})</summary>
            <table className="pm-table">
              <thead>
                <tr>
                  <th>Trainer</th>
                  <th>Team</th>
                  <th className="pm-r">Ace</th>
                </tr>
              </thead>
              <tbody>
                {loc.trainers.map((t, i) => (
                  <tr key={`${t.cls}-${t.name}-${i}`}>
                    <td>
                      {displayName(data, t.cls)} {t.name}
                    </td>
                    <td className="pm-note">{t.party.map((p) => displayName(data, p)).join(", ")}</td>
                    <td className="pm-r">{t.levels.length ? Math.max(...t.levels) : "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </section>
      )}

      {f.lateBosses.length > 0 && (
        <section className="pm-block">
          <details>
            <summary>Later visits and rematches ({f.lateBosses.length})</summary>
            {f.lateBosses.map((b, i) => (
              <BossRow key={`${b.name}-${i}`} boss={b} />
            ))}
          </details>
        </section>
      )}

      {isBare && <p className="pm-empty">No Pokémon or battles recorded here.</p>}
    </div>
  );
}
