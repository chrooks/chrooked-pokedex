/* How a move reads on the deck: its name in its type's color, then type, category and
   power. The same chips as the dex, so nothing depends on color alone. */

import type { CSSProperties, ReactNode } from "react";
import { typeSlug } from "../../lib/format";
import type { MoveFacts } from "../../lib/redesign";
import { CATEGORIES, CategoryChip, type Category } from "../CategoryChip";
import { TypeChip } from "../TypeChip";

export function typeTint(facts: MoveFacts | undefined): { style?: CSSProperties; "data-typed"?: true } {
  if (!facts?.type) return {};
  return { style: { "--type": `var(--type-${typeSlug(facts.type)})` } as CSSProperties, "data-typed": true };
}

/** The pool stores 0 or 1 for a move whose power is not one fixed number. */
const hasPower = (facts: MoveFacts) => facts.power !== null && facts.power > 1;

export function MoveMeta({ facts, note }: { facts: MoveFacts | undefined; note: ReactNode }) {
  const category = CATEGORIES.find((c) => c === facts?.category) as Category | undefined;
  return (
    <span className="rd-meta">
      <span>{facts?.type && <TypeChip type={facts.type} variant="code" />}</span>
      <span>{category && <CategoryChip category={category} variant="icon" />}</span>
      <span className="mono rd-meta__power" title="Base power">
        {facts === undefined ? "" : hasPower(facts) ? facts.power : "—"}
      </span>
      <span className="rd-note">{note}</span>
    </span>
  );
}
