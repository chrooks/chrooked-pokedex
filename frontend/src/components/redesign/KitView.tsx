/* The finished kit (A4: check it) and the hand editor. The desk always shows live
   fields; the phone shows text until Edit is tapped, so a scroll cannot change a value.
   A field commits when you leave it, with no confirm per row. */

import { useEffect, useRef } from "react";
import { STAT_LABEL, STAT_ORDER, type StatKey } from "../../lib/format";
import {
  addRow, editCount, editRow, inRoster, removeRow,
  type Draft, type DraftRow, type Hand, type Kit, type Today,
} from "../../lib/redesign";
import { IconClose } from "../icons";

const STAT_BAR_MAX = 160;

export function StatBar({ value }: { value: number }) {
  return (
    <span className="rd-bar" aria-hidden="true">
      <span style={{ transform: `scaleX(${Math.min(1, value / STAT_BAR_MAX)})` }} />
    </span>
  );
}

const total = (stats: Record<StatKey, number>) => STAT_ORDER.reduce((sum, key) => sum + stats[key], 0);

/** Commit on leave or Enter; put the last good value back when the entry is not valid. */
function Field({
  value, onCommit, type = "text", ...rest
}: {
  value: string | number;
  onCommit: (value: string) => void;
  type?: "text" | "number";
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "type" | "onBlur" | "onKeyDown">) {
  return (
    <input
      {...rest}
      key={String(value)}
      type={type}
      defaultValue={value}
      autoComplete="off"
      onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()}
      onBlur={(event) => {
        const field = event.currentTarget;
        const next = field.value.trim();
        if (type === "number" && (next === "" || !field.checkValidity())) field.value = String(value);
        else if (next !== String(value)) onCommit(next);
      }}
    />
  );
}

interface Props {
  title: string;
  draft: Draft;
  built: Kit;
  hand: Hand;
  lost: string[];
  today: Today | null;
  moves: ReadonlyMap<string, string>;
  abilities: ReadonlyMap<string, string>;
  /** Fields are live. False on the phone until Edit, and on a Done kit. */
  isEditing: boolean;
  onEdit?: () => void;
  onDone?: () => void;
  onChange: (draft: Draft) => void;
  onReset: () => void;
}

export function KitView({
  title, draft, built, hand, lost, today, moves, abilities, isEditing, onEdit, onDone, onChange, onReset,
}: Props) {
  const focusRow = useRef<number | null>(null);
  const root = useRef<HTMLElement>(null);
  useEffect(() => {
    if (focusRow.current === null) return;
    root.current?.querySelector<HTMLInputElement>(`[data-row="${focusRow.current}"]`)?.focus();
    focusRow.current = null;
  }, [draft]);

  const edits = editCount(draft, built);
  const drift = total(draft.stats) - total(built.stats);
  const builtRows = new Set(built.learnset.map((row) => `${row.level} ${row.move}`));
  const todayMoves = new Set(today?.learnset.map((row) => row.move));
  const isMine = (row: DraftRow) =>
    hand.moves.includes(row.move) || !builtRows.has(`${row.level} ${row.move}`);
  const noteFor = (row: DraftRow) =>
    inRoster(row.move, moves) === null
      ? "not in closed games"
      : isMine(row) ? "edited by you" : todayMoves.has(row.move) ? "" : "new";
  const isAbilityMine = hand.ability || draft.ability !== built.ability;
  const isAbilityKnown = inRoster(draft.ability, abilities) !== null;

  return (
    <section className="rd-kit" ref={root} aria-label="Finished kit">
      <div className="rd-kit__head">
        <h3>{title}</h3>
        {edits > 0 && (
          <button type="button" className="btn" onClick={onReset}>
            Undo my {edits === 1 ? "edit" : `${edits} edits`}
          </button>
        )}
        {!isEditing && onEdit && (
          <button type="button" className="btn" onClick={onEdit}>Edit</button>
        )}
      </div>

      <div className="rd-kit__ability" data-mine={isAbilityMine} data-bad={!isAbilityKnown}>
        <span className="rd-label" id="rd-ability-label">Ability</span>
        {isEditing ? (
          <Field
            className="rd-field" aria-labelledby="rd-ability-label" list="rd-abilities" value={draft.ability}
            aria-invalid={!isAbilityKnown}
            onCommit={(value) => onChange({ ...draft, ability: inRoster(value, abilities) ?? value })}
          />
        ) : (
          <strong>{draft.ability}</strong>
        )}
        <span className="rd-note">
          {!isAbilityKnown ? "not in closed games" : isAbilityMine ? "edited by you" : lost.length > 0 ? `replaces ${lost.join(", ")}` : ""}
        </span>
      </div>

      <div className="rd-stats">
        {STAT_ORDER.map((key) => {
          const isStatMine = hand.stats.includes(key) || draft.stats[key] !== built.stats[key];
          return (
            <div className="rd-stat" key={key} data-mine={isStatMine}>
              <span className="mono rd-stat__key">{STAT_LABEL[key]}</span>
              <StatBar value={draft.stats[key]} />
              {isEditing ? (
                <Field
                  className="rd-field mono" type="number" inputMode="numeric" min={1} max={255} required
                  aria-label={STAT_LABEL[key]} value={draft.stats[key]}
                  onCommit={(value) => onChange({ ...draft, stats: { ...draft.stats, [key]: Number(value) } })}
                />
              ) : (
                <span className="mono rd-stat__value">{draft.stats[key]}</span>
              )}
              <span className="rd-note">
                {draft.stats[key] !== built.stats[key] ? `was ${built.stats[key]}` : isStatMine ? "edited by you" : ""}
              </span>
            </div>
          );
        })}
        <p className="rd-total mono">
          Total {total(draft.stats)}
          {drift !== 0 && <span data-mine="true"> ({drift > 0 ? "+" : ""}{drift})</span>}
        </p>
      </div>

      <ol className="rd-moves" data-editing={isEditing}>
        {draft.learnset.map((row) => {
          const isKnown = inRoster(row.move, moves) !== null;
          return (
            <li key={row.key} data-mine={isMine(row)} data-bad={!isKnown}>
              {isEditing ? (
                <>
                  <Field
                    className="rd-field mono" type="number" inputMode="numeric" min={0} max={100} required
                    aria-label={`Level for ${row.move || "new move"}`} value={row.level}
                    onCommit={(value) => onChange(editRow(draft, row.key, { level: Number(value) }))}
                  />
                  <Field
                    className="rd-field" list="rd-moves" aria-label="Move" data-row={row.key} value={row.move}
                    aria-invalid={!isKnown}
                    onCommit={(value) => onChange(editRow(draft, row.key, { move: inRoster(value, moves) ?? value }))}
                  />
                </>
              ) : (
                <>
                  <span className="mono rd-moves__level">{row.level}</span>
                  <span className="rd-moves__name">{row.move}</span>
                </>
              )}
              <span className="rd-note">{noteFor(row)}</span>
              {isEditing && (
                <button
                  type="button" className="rd-remove" aria-label={`Remove ${row.move || "new move"}`}
                  onClick={() => onChange(removeRow(draft, row.key))}
                >
                  <IconClose />
                </button>
              )}
            </li>
          );
        })}
      </ol>
      {isEditing && (
        <div className="rd-kit__foot">
          <button
            type="button" className="btn"
            onClick={() => {
              const added = addRow(draft);
              focusRow.current = added.key;
              onChange(added.draft);
            }}
          >
            Add a move
          </button>
          {onDone && <button type="button" className="btn" onClick={onDone}>Done editing</button>}
        </div>
      )}
    </section>
  );
}
