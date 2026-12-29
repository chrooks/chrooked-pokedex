/* Shared read-only context for one rendered progression map: the data, the
   species with live Canon types joined, the type matcher, and the active type.
   One provider at the view root so the panels never re-plumb the same props. */

import { createContext, useContext } from "react";
import type { ProgressionMap } from "../../types";
import type { ViewState } from "../../hooks/useUrlState";
import type { ResolvedSpecies, TypeMatcher } from "../../lib/progression";

export interface ProgressionCtx {
  slug: string;
  data: ProgressionMap;
  species: Record<string, ResolvedSpecies>;
  matcher: TypeMatcher;
  /** Display-cased monotype filter ("Fire"), or null. */
  type: string | null;
  /** A registered Target bound to this map's namespace, or null. */
  targetId: string | null;
  /** The URL-state writer, so a species name can open its dex profile. */
  update: (patch: Partial<ViewState>) => void;
}

export const ProgressionContext = createContext<ProgressionCtx | null>(null);

export function useProgression(): ProgressionCtx {
  const ctx = useContext(ProgressionContext);
  if (ctx === null) throw new Error("useProgression outside a ProgressionView");
  return ctx;
}
