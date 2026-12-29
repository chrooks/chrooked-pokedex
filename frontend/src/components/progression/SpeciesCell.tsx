/* One species as the map shows it: name, live types, and the type-filter note
   (evolution path or "evolves out of"). `SpeciesName` is the single place a
   species name renders: a Canon match links to its dex profile (#145), on the
   map's Target backdrop when one is registered; no match stays plain text. */

import type { MouseEvent } from "react";
import { TypeChip } from "../TypeChip";
import { hrefFor } from "../../hooks/useUrlState";
import { pathText, speciesLinkPatch, speciesName } from "../../lib/progression";
import { useProgression } from "./context";

/** A plain left click navigates in place; modified clicks keep the browser's
    own behavior (new tab, new window) through the real href. */
function isPlainClick(e: MouseEvent): boolean {
  return e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
}

export function SpeciesName({ spKey }: { spKey: string }) {
  const { data, species, targetId, update } = useProgression();
  const sp = species[spKey];
  // Only a live Canon match links; an id the dex does not serve stays plain.
  const id = sp?.source === "canon" ? sp.chrooked_id : null;
  const name = speciesName(data, spKey);
  if (id === null) return <span className="pm-species__name">{name}</span>;
  const patch = speciesLinkPatch(id, targetId);
  return (
    <a
      className="pm-species__name pm-species__name--link"
      href={hrefFor(patch)}
      data-chrooked-id={id}
      onClick={(e) => {
        if (!isPlainClick(e)) return;
        e.preventDefault();
        update(patch, { push: true }); // Back returns to the map
      }}
    >
      {name}
    </a>
  );
}

export function SpeciesTypes({ spKey }: { spKey: string }) {
  const { species } = useProgression();
  const sp = species[spKey];
  if (!sp) return null;
  return (
    <span className="pm-types">
      {sp.types.map((t) => (
        <TypeChip key={t} type={t} />
      ))}
      {sp.source === "game" ? (
        <span className="pm-note" title="No Canon dex match; showing the game's own types">
          {" "}
          (game types)
        </span>
      ) : sp.gameDiffers ? (
        <span className="pm-note" title={`The unmodded game file says ${sp.gameTypes.join("/")}`}>
          {" "}
          · game: {sp.gameTypes.join("/")}
        </span>
      ) : null}
    </span>
  );
}

export function TypeNote({ spKey }: { spKey: string }) {
  const { data, matcher, type } = useProgression();
  if (!type) return null;
  const m = matcher.match(spKey, type);
  if (m.kind === "evo" && m.path) return <div className="pm-evo">{pathText(data, m.path)}</div>;
  if (m.kind === "direct" && m.loses) return <div className="pm-warn">evolves out of {type}</div>;
  return null;
}

export function SpeciesCell({ spKey }: { spKey: string }) {
  return (
    <>
      <SpeciesName spKey={spKey} /> <SpeciesTypes spKey={spKey} />
      <TypeNote spKey={spKey} />
    </>
  );
}

/** Row tint for the type filter: has it now, evolves into it, or neither. */
export function useRowClass(): (spKey: string) => string {
  const { matcher, type } = useProgression();
  return (spKey) => {
    if (!type) return "";
    const m = matcher.match(spKey, type).kind;
    return m === "direct" ? "pm-hit-direct" : m === "evo" ? "pm-hit-evo" : "pm-miss";
  };
}
