/**
 * M4 T11 in a real browser: the private preview shows generated names and numbers in both
 * districts, under a label that cannot be missed. It takes no picture and prints only counts,
 * because the log of this repository's checks is public.
 */
import { readFileSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { join } from "node:path";
import type { Browser } from "playwright-core";
import { afterAll, beforeAll, expect, test } from "vitest";
import { launchBrowser } from "../../map-page/tests/browser.ts";
import { buildPreviewServer } from "../src/server.ts";
import { quietly } from "./quiet.ts";

const folder = join(process.env["NAVMAP_TEST_OUT"]!, "preview");
const about = await quietly(() => JSON.parse(readFileSync(join(folder, "preview.json"), "utf8")))();
const app = buildPreviewServer(folder, process.env["NAVMAP_TEST_PACK"]!);
let browser: Browser;
let site: string;
beforeAll(async () => {
  await app.listen({ host: "127.0.0.1", port: 0 });
  site = `http://127.0.0.1:${(app.server.address() as AddressInfo).port}`;
  browser = await launchBrowser();
});
afterAll(async () => {
  await browser?.close();
  await app.close();
});

/** What the map shows now, in the page itself: counts, and whether each thing is in the data. */
const drawn = () => {
  const map = (globalThis as any).previewmap;
  const seen = (layer: string, field: string) =>
    [...new Set(map.queryRenderedFeatures({ layers: [layer] }).map((f: any) => f.properties[field]))] as string[];
  const numbers = seen("own-number", "number");
  return {
    names: seen("own-street-name", "name").length, numbers: numbers.length,
    plain: numbers.every((text) => /^\d+[A-Z]?$/.test(text)),
    buildings: map.queryRenderedFeatures({ layers: ["building-fill"] }).length,
  };
};

test("T11 both districts show names and numbers under the test-data label", quietly(async () => {
  for (const [width, height] of [[390, 844], [1280, 800]] as const) {
    const context = await browser.newContext({ viewport: { width, height }, locale: "fr-FR" });
    const page = await context.newPage();
    const requests: string[] = [];
    const problems: string[] = [];
    context.on("request", (request) => requests.push(new URL(request.url()).origin));
    page.on("pageerror", () => problems.push("page error"));
    page.on("console", (message) => {
      if (message.type() === "error" && !message.text().includes("GL Driver Message")) problems.push("console error");
    });
    for (const { key, center, position } of about.districts) {
      await page.goto("about:blank");
      await page.goto(`${site}/#${key}`);
      await page.waitForSelector(`body[data-district="${key}"]`);
      await page.evaluate(async () => {
        const map = (globalThis as any).previewmap;
        const quiet = new Promise((resolve) => map.once("idle", resolve)); // everything loaded, drawn and placed
        map.triggerRepaint();
        await quiet;
      });
      const opened = await page.evaluate(drawn);
      console.log(`RECORD ${key} as it opens at ${width} x ${height}: ${JSON.stringify(opened)}`);
      expect(opened.names).toBeGreaterThanOrEqual(2);
      await page.evaluate(async ([lon, lat]) => {
        const map = (globalThis as any).previewmap;
        map.jumpTo({ center: [lon, lat], zoom: 17.5 });
        await new Promise((resolve) => map.once("idle", resolve));
      }, center as [number, number]);
      const seen = await page.evaluate(drawn);
      console.log(`RECORD ${key} at ${width} x ${height}: ${JSON.stringify(seen)}`);
      expect(seen.names).toBeGreaterThanOrEqual(1);
      expect(seen.numbers).toBeGreaterThanOrEqual(10);
      expect(seen.plain).toBe(true);
      expect(seen.buildings).toBeGreaterThanOrEqual(20);
      // The label and the district's position mark are inside the window, unobstructed.
      for (const [selector, text] of [["#label", "DONNÉES DE TEST"], ["#position", position]] as const) {
        const place = (await page.locator(selector).boundingBox())!;
        expect(place.y >= 0 && place.x >= 0 && place.y + place.height <= height && place.x + place.width <= width).toBe(true);
        expect((await page.locator(selector).innerText()).includes(text)).toBe(true);
        const covered = await page.evaluate(([x, y, own]) =>
          !document.elementFromPoint(x as number, y as number)?.closest(own as string), [place.x + 20, place.y + 12, selector]);
        expect(covered).toBe(false);
      }
      expect(await page.locator("main .mark").isVisible()).toBe(true);
      // A tap on a house opens its address.
      const { numbered } = await page.evaluate(() => {
        const map = (globalThis as any).previewmap;
        const one = map.queryRenderedFeatures({ layers: ["own-number"] })[0];
        return { numbered: one.properties.index as number };
      });
      await page.evaluate((hash) => { location.hash = hash; }, `${key}/${numbered}`);
      await page.waitForSelector("#place:not([hidden])");
      const words = (await page.locator("#address").innerText()).split(" ");
      expect(/^\d+[A-Z]?$/.test(words[0]!) && words.length > 1).toBe(true);
    }
    expect([...new Set(requests)].filter((origin) => origin !== site && origin !== "null")).toEqual([]);
    expect(problems).toEqual([]);
    await context.close();
  }
}));
