import { describe, it, expect } from "vitest";
import {
  ENGINES,
  engineLabel,
  mapForTarget,
  isAddDraftReady,
  isDirtyTreeStatus,
  normalizeDraft,
} from "./targets";

describe("engine options (ac9)", () => {
  it("offers pokeemerald first, essentials second", () => {
    expect(ENGINES).toEqual(["pokeemerald", "essentials", "rejuv"]);
  });

  it("labels both engines plainly (version shows in the readout, not the label)", () => {
    expect(engineLabel("pokeemerald")).toBe("pokeemerald");
    expect(engineLabel("essentials")).toBe("Essentials");
    expect(engineLabel("rejuv")).toBe("Rejuvenation");
  });
});

describe("add-draft readiness (ac9)", () => {
  it("requires a non-blank label and path", () => {
    expect(
      isAddDraftReady({ label: "Dreamstone", path: "/forks/ds", engine: "pokeemerald" }),
    ).toBe(true);
    expect(isAddDraftReady({ label: "  ", path: "/forks/ds", engine: "pokeemerald" })).toBe(
      false,
    );
    expect(isAddDraftReady({ label: "DS", path: "   ", engine: "pokeemerald" })).toBe(false);
  });

  it("trims label and path for the wire", () => {
    expect(
      normalizeDraft({ label: "  DS  ", path: "  /forks/ds  ", engine: "pokeemerald" }),
    ).toEqual({ label: "DS", path: "/forks/ds", engine: "pokeemerald" });
  });
});

describe("dirty-tree detection (ac11)", () => {
  it("recognizes a 409 as the dirty-working-tree refusal", () => {
    expect(isDirtyTreeStatus(409)).toBe(true);
    expect(isDirtyTreeStatus(422)).toBe(false);
    expect(isDirtyTreeStatus(null)).toBe(false);
  });
});

describe("mapForTarget", () => {
  const map = (slug: string, target_id: string | null = null) =>
    ({ slug, label: slug, engine: "essentials", target_id });
  const target = (id: string, namespace: string | null) =>
    ({ id, label: id, path: "/x", engine: "essentials" as const, namespace });

  it("finds the map committed under the Target's namespace", () => {
    const maps = [map("nova"), map("solar-eclipse", "solar-eclipse")];
    expect(mapForTarget(target("solar-eclipse", "solar-eclipse"), maps)?.slug).toBe("solar-eclipse");
  });

  it("matches a second Target on the same namespace, not only the first", () => {
    const maps = [map("solar-eclipse", "first-target")];
    expect(mapForTarget(target("second-target", "solar-eclipse"), maps)?.slug).toBe("solar-eclipse");
  });

  it("returns null with no namespace or no map for it", () => {
    expect(mapForTarget(target("a", null), [map("nova")])).toBeNull();
    expect(mapForTarget(target("a", "rejuv"), [map("nova")])).toBeNull();
  });
});
