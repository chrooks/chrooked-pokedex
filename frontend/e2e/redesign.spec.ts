/* The closed-game redesign deck (#129), driven on the phone and at the desk against
   an in-memory API: what is sent, when, and what is blocked. */

import { expect, test, type Page } from "@playwright/test";

const stats = { hp: 65, atk: 80, def: 60, spa: 135, spd: 80, spe: 120 };
const abilities = { primary: "Cursed Body", secondary: "Levitate", hidden: null };
const kit = {
  abilities, stats,
  learnset: [{ level: 0, move: "Shadow Ball" }, { level: 1, move: "Hypnosis" }, { level: 26, move: "Hex" }],
};
const direction = (headline: string) => ({ headline, abilities, stats, keeps: "Hypnosis, Hex", gives_up: "The claws" });
const mon = (id: string, name: string, state: string) => ({
  id, name, state, lost: ["Medium"], broken_moves: ["Lick"], attack_count: 22, error: null, left_as_is: false,
  today: { types: ["Ghost", "Poison"], stats, abilities: [{ slot: "primary", name: "Medium", description: "Contact moves use Sp. Atk.", custom: true }],
    learnset: [{ level: 1, move: "Hypnosis", type: "Psychic", category: "status", power: 0, custom: false, broken: false }, { level: 16, move: "Lick", type: "Ghost", category: "physical", power: 30, custom: false, broken: true }] },
  directions: [direction("Special ghost"), direction("Physical brawler")],
  ability_options: [{ name: "Infiltrator", slot: "hidden", why: "Slips through walls.", but: "No power." }],
  choice: state === "ready" ? direction("Special ghost") : null,
  built: state === "ready" ? kit : null, kit: state === "ready" ? kit : null,
  hand: { abilities: [], stats: [], moves: [], removed: [] },
});

async function openDeck(page: Page) {
  const items = [mon("gengar", "Gengar", "pick"), mon("lucario", "Lucario", "pick"), mon("reuniclus", "Reuniclus", "ready")];
  const sent: { url: string; body: unknown }[] = [];
  await page.route(/\/api\//, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (!path.startsWith("/api/redesign")) return route.fulfill({ json: [] });
    if (path === "/api/redesign") return route.fulfill({ json: items });
    if (path.endsWith("/roster"))
      return route.fulfill({ json: { moves: [["Shadow Ball", "Ghost", 80], ["Hypnosis", "Psychic", 0], ["Hex", "Ghost", 65], ["Dark Pulse", "Dark", 80]].map(
        ([name, type, power]) => ({ name, type, power, category: power === 0 ? "status" : "special" })), abilities: ["Cursed Body", "Levitate", "Infiltrator"].map((name) => ({ name, description: `${name} text` })) } });
    sent.push({ url: path, body: request.postDataJSON() });
    const item = items.find((i) => path.includes(i.id))!;
    if (path.endsWith("/pick") || path.endsWith("/change")) item.state = "building";
    if (path.endsWith("/confirm")) item.state = "done";
    if (path.endsWith("/kit")) item.kit = request.postDataJSON();
    return route.fulfill({ json: item });
  });
  await page.goto("/?kind=redesigns");
  await expect(page.getByRole("heading", { name: "Redesigns" })).toBeVisible();
  return sent;
}

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("undo sends nothing; an untouched pick is sent once after the hold", async ({ page }) => {
    await page.clock.install();
    const sent = await openDeck(page);
    await page.getByRole("button", { name: "Gengar" }).click();
    await page.getByRole("button", { name: /Special ghost/ }).click();
    await expect(page.getByRole("heading", { name: "Lucario" })).toBeVisible(); // straight to the next mon
    await page.clock.runFor(3000);
    await page.getByRole("button", { name: "Undo" }).click();
    await page.clock.runFor(8000);
    expect(sent).toEqual([]);
    await page.getByRole("button", { name: /Physical brawler/ }).click();
    await page.clock.runFor(4000);
    expect(sent).toEqual([]);
    await page.clock.runFor(1500);
    await expect.poll(() => sent).toEqual([{ url: "/api/redesign/gengar/pick", body: { direction: 1 } }]);
  });

  test("fields need Edit; an unknown move blocks approval; targets fit a thumb", async ({ page }) => {
    const sent = await openDeck(page);
    await page.getByRole("button", { name: "Reuniclus" }).click();
    await expect(page.getByLabel("Move", { exact: true })).toHaveCount(0);
    await page.getByRole("button", { name: "Edit", exact: true }).click();
    const move = page.getByLabel("Move", { exact: true }).last();
    await move.fill("Wraithstrike");
    await move.blur();
    await expect(page.getByText("not in closed games")).toBeVisible();
    await expect(page.getByRole("button", { name: "Fix the marked move first" })).toBeDisabled();
    expect(sent).toEqual([]);
    for (const box of await page.locator(".rd button:visible, .rd input:visible").all())
      expect((await box.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    await page.getByLabel("Move", { exact: true }).last().fill("dark pulse");
    await page.getByLabel("Move", { exact: true }).last().press("Enter");
    await page.getByRole("button", { name: "Looks right" }).click();
    await expect.poll(() => sent.map((s) => s.url)).toEqual(["/api/redesign/reuniclus/kit", "/api/redesign/reuniclus/confirm"]);
    expect(sent[1].body).toMatchObject({ kit: { learnset: [{}, {}, { level: 26, move: "Dark Pulse" }] } });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  });

  test("the back gesture returns to the queue", async ({ page }) => {
    await openDeck(page);
    await page.getByRole("button", { name: "Gengar" }).click();
    await page.goBack();
    await expect(page.getByRole("navigation", { name: "Queue" })).toBeVisible();
  });
});

test("desk: the same move shares a line, and an option drops into a slot", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const sent = await openDeck(page);
  await page.getByRole("button", { name: "Reuniclus" }).click();
  await expect(page.locator("#rd-abilities option").first()).toHaveText("Cursed Body: Cursed Body text");
  const line = page.locator(".rd-moves li", { has: page.locator('input[value="Hypnosis"]') });
  await expect(line.locator(".rd-was")).toContainText("Hypnosis");
  const hex = page.locator(".rd-moves li", { has: page.locator('input[value="Hex"]') }).locator(".rd-meta").first();
  await expect(hex).toHaveText("GHO65new");
  await expect(hex.getByTitle("Special")).toBeVisible();
  await page.getByRole("group", { name: "Use Infiltrator as" }).getByRole("button", { name: "Primary" }).click();
  await expect(page.getByLabel("Primary ability")).toHaveValue("Infiltrator");
  await expect(page.getByRole("group", { name: "Use Cursed Body as" })).toBeVisible(); // swapped out, still on offer
  await expect.poll(() => sent.map((s) => s.url)).toEqual(["/api/redesign/reuniclus/kit"]);
});

test("desk: number keys pick, but not while typing", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const sent = await openDeck(page);
  await page.getByRole("button", { name: "Gengar" }).click();
  await page.getByLabel("Say what you want instead").fill("2 fast");
  await expect(page.getByText("Building Gengar")).toHaveCount(0);
  await page.getByLabel("Say what you want instead").blur();
  await page.keyboard.press("2");
  await expect(page.getByText("Building Gengar")).toBeVisible();
  // A second pick sends the first at once and can still be undone itself.
  await page.keyboard.press("1");
  await expect(page.getByText("Building Lucario")).toBeVisible();
  await expect.poll(() => sent.map((s) => s.url)).toEqual(["/api/redesign/gengar/pick"]);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("heading", { name: "Lucario" })).toBeVisible();
});
