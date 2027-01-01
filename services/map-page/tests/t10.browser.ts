/** Acceptance test T10: the real page in a real browser, at the size of a phone. */
import { type ChildProcess, spawn } from "node:child_process";
import { once } from "node:events";
import { existsSync, readFileSync, statSync } from "node:fs";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { extname, join, normalize } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import type { Browser, Page } from "playwright-core";
import { afterAll, beforeAll, describe, expect, onTestFailed, test } from "vitest";
import { distanceM } from "../public/search.js";
import { Pack } from "../src/pack.ts";
import { launchBrowser } from "./browser.ts";

const OUT = process.env["NAVMAP_TEST_OUT"] ?? "";
const PACK = readFileSync(join(OUT, "pack-folder"), "utf8").trim();
const TYPES: Record<string, string> = {
  ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript",
  ".json": "application/json", ".pbf": "application/x-protobuf",
};
const pack = new Pack(PACK);
let browser: Browser;
let live: ChildProcess;
let plain: Server;
const sites: Record<string, string> = {};

/** An ordinary file server, as any web host is. */
function serveFiles(folder: string): Server {
  return createServer((request, response) => {
    const path = normalize(new URL(request.url ?? "/", "http://x").pathname);
    const file = join(folder, path === "/" ? "index.html" : path);
    const found = existsSync(file) && statSync(file).isFile();
    response.writeHead(found ? 200 : 404, { "content-type": TYPES[extname(file)] ?? "text/plain" });
    response.end(found ? readFileSync(file) : "");
  });
}

beforeAll(async () => {
  live = spawn("python", ["-m", "mapdata", "serve", "--pack", PACK], {
    cwd: join(import.meta.dirname, "../../pipeline"), stdio: ["ignore", "pipe", "inherit"],
  });
  const [first] = (await once(live.stdout!, "data")) as [Buffer];
  sites["live"] = first.toString().trim().split(" ").at(-1)!;
  // The routing service starts next to the page and needs a moment before it answers.
  const [lon, lat] = pack.manifest.center;
  const end = pack.search("cathedrale")[0]!;
  const ask = `${sites["live"]}/route?from=${lon},${lat}&to=${end.lon},${end.lat}`;
  let status = 0;
  for (let attempt = 0; attempt < 100 && status !== 200; attempt++) {
    if (attempt > 0) await sleep(200);
    status = await fetch(ask).then((answer) => answer.status, () => 0);
  }
  if (status !== 200) throw new Error(`the live page gives no route: ${ask} answered ${status}`);
  plain = serveFiles(join(OUT, "static-page"));
  await once(plain.listen(0, "127.0.0.1"), "listening");
  sites["static"] = `http://127.0.0.1:${(plain.address() as AddressInfo).port}`;
  browser = await launchBrowser();
});
afterAll(async () => {
  await browser?.close();
  plain?.close();
  live?.kill("SIGTERM");
  pack.close();
});

type Seen = { page: Page; requests: string[]; problems: string[]; warnings: string[]; answers: string[] };

async function open(site: string): Promise<Seen> {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true, locale: "fr-FR",
  });
  const page = await context.newPage();
  const seen: Seen = { page, requests: [], problems: [], warnings: [], answers: [] };
  context.on("request", (request) => seen.requests.push(request.url()));
  page.on("pageerror", (error) => seen.problems.push(error.message));
  page.on("console", (message) => {
    // Drawing without a graphics card makes the driver comment on its speed. That is not the page.
    if (message.text().includes("GL Driver Message")) return;
    if (message.type() === "error") seen.problems.push(message.text());
    // A warning depends on the browser's version and machine: it is recorded and fails nothing.
    if (message.type() === "warning") seen.warnings.push(message.text());
  });
  page.on("response", async (response) => {
    if (/search|route|json/.test(response.url())) seen.answers.push(await response.text().catch(() => ""));
  });
  await page.goto(`${sites[site]}/`);
  await page.waitForSelector("body[data-map=ready]");
  await settled(page);
  return seen;
}
/** "idle" comes when every tile is loaded and every label has its place. */
const settled = (page: Page) =>
  page.evaluate(() => new Promise<void>((done) => {
    const map = (globalThis as any).navmap;
    map.once("idle", () => done());
    map.triggerRepaint();
  }));
/** What is really on the screen in the given layers of the map, with the text that each label shows (style.js). */
const drawn = (page: Page, layers: string[]): Promise<(string | null)[]> =>
  page.evaluate((ids) => (globalThis as any).navmap.queryRenderedFeatures({ layers: ids })
    .map((feature: any) => feature.properties["name:fr"] ?? feature.properties.name ?? null), layers);
/** A P-number as the proprietary database defines it. */
const P_NUMBER = /\bP\d{4,12}\b/;

describe.each(["live", "static"])("T10 the %s page", (site) => {
  test("shows Ouagadougou, finds a landmark and draws the route, from this machine only", async () => {
    const { page, requests, problems, warnings, answers } = await open(site);
    // If a step below fails, this says what the browser complained about and what the page asked for.
    onTestFailed(() => console.log(`RECORD T10 ${site} failed: ${JSON.stringify({
      problems, warnings, asked: requests.filter((url) => /search|route/.test(url)),
    })}`));
    const shot = (name: string) => page.screenshot({ path: join(OUT, `${site}-${name}.png`) });
    await shot("1-start");

    // The map of Ouagadougou, filling the phone's width, with its attribution in view.
    const [lon, lat] = await page.evaluate(() => (globalThis as any).navmap.getCenter().toArray());
    expect(pack.contains([lon, lat])).toBe(true);
    expect((await drawn(page, ["road-primary", "road-trunk", "road-secondary"])).length).toBeGreaterThan(20);
    expect(await drawn(page, ["town-name", "district-name"])).toContain("Ouagadougou");
    expect((await page.locator("#map").boundingBox())?.width).toBe(390);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
    const credit = page.getByRole("link", { name: "© OpenStreetMap contributors" });
    expect(await credit.getAttribute("href")).toBe("https://www.openstreetmap.org/copyright");
    const inView = async () => {
      const box = (await credit.boundingBox())!;
      const onTop = await page.evaluate(([x, y]) => document.elementFromPoint(x!, y!)?.textContent ?? "",
        [box.x + box.width / 2, box.y + box.height / 2]);
      return box.x >= 0 && box.x + box.width <= 390 && box.y + box.height <= 844 && onTop.includes("OpenStreetMap");
    };
    expect(await inView()).toBe(true);

    // A landmark by name.
    await page.getByRole("searchbox").tap();
    await page.getByRole("searchbox").pressSequentially("cathedrale", { delay: 20 });
    const first = page.locator("#results button").first();
    await first.filter({ hasText: "Cathédrale de l'Immaculée-Conception" }).waitFor();
    await shot("2-search");
    await first.tap();

    // The route to it, drawn from the start to the landmark.
    await page.waitForSelector("body[data-route=drawn]");
    await settled(page);
    await shot("3-route");
    expect((await drawn(page, ["route"])).length).toBeGreaterThan(0);
    const line: [number, number][] = await page.evaluate(
      async () => (await (globalThis as any).navmap.getSource("route").getData()).geometry.coordinates);
    expect(line.length).toBeGreaterThan(10);
    for (const point of [line[0]!, line.at(-1)!]) {
      const inside = await page.evaluate((at) => {
        const map = (globalThis as any).navmap;
        const { x, y } = map.project(at);
        return x > 0 && y > 0 && x < map.getContainer().clientWidth && y < map.getContainer().clientHeight;
      }, point);
      expect(inside).toBe(true);
    }
    // The line ends at the landmark that was found, and the live page asked for exactly that place.
    const landmark = pack.search("cathedrale")[0]!;
    expect(distanceM(line.at(-1)!, [landmark.lon, landmark.lat])).toBeLessThan(500);
    if (site === "live") {
      const end = `to=${landmark.lon.toFixed(6)},${landmark.lat.toFixed(6)}`;
      expect(requests.map((url) => decodeURIComponent(url)).filter((url) => url.includes("/route?") && url.includes(end)))
        .toHaveLength(1);
    }
    expect(await page.locator("#summary").textContent()).toMatch(/^\d+([,.]\d)? k?m · \d+ min/);
    expect(await page.locator("#steps li").count()).toBeGreaterThan(2);
    expect(await inView()).toBe(true);
    const sample = page.locator("#sample");
    if (site === "static") {
      expect(await sample.textContent()).toContain("Trajet d’exemple");
      expect(await sample.isVisible()).toBe(true);
      expect(await page.locator("#demo").isVisible()).toBe(true);
    } else {
      expect(await sample.isVisible()).toBe(false);
    }

    // Street names and house numbers on the screen and in the answers all come from OpenStreetMap.
    await page.evaluate(() => (globalThis as any).navmap.jumpTo({ center: [-1.5197, 12.3714], zoom: 15.5 }));
    await settled(page);
    await shot("4-streets");
    const items = pack.items();
    // The pack's street names, in every spelling that OpenStreetMap has for them.
    const streets = new Set(items.filter((item) => item.kind === "street")
      .flatMap((item) => [item.name, ...item.other_names.split("; ")]));
    const labels = (await drawn(page, ["street-name"])).filter((name) => name !== null);
    // How many names fit depends on how wide this machine's letters are. Arial gives 108 px here.
    const measured = await page.evaluate(() => {
      const pen = document.createElement("canvas").getContext("2d")!;
      pen.font = "12px sans-serif";
      return {
        reference_text_px: Math.round(pen.measureText("Avenue de la Nation").width * 10) / 10,
        map_height_px: (globalThis as any).navmap.getContainer().clientHeight as number,
      };
    });
    console.log(`RECORD T10 ${site}: ${JSON.stringify({ street_names: labels.length, ...measured, warnings })}`);
    expect(labels.length).toBeGreaterThan(5);
    for (const name of labels) expect(streets, name).toContain(name);
    // The map draws no house number at all, and the answers that are checked next are really there.
    expect(await page.evaluate(() => (globalThis as any).navmap.getStyle().layers
      .filter((layer: any) => layer["source-layer"] === "housenumber").length)).toBe(0);
    expect(answers.filter((answer) => answer.includes('"osm":"')).length).toBeGreaterThan(0);
    for (const answer of answers) {
      for (const [, osm] of answer.matchAll(/"osm":"([^"]*)"/g)) expect(osm).toMatch(/^(node|way|relation)\/\d+$/);
      expect(answer).not.toMatch(P_NUMBER);
    }
    const words = await page.evaluate(() => document.body.innerText);
    expect(words).not.toMatch(P_NUMBER);

    // No sign-in, and no other machine.
    expect(words).not.toMatch(/connexion|se connecter|s.inscrire|mot de passe|compte|sign.?in|log.?in|password/i);
    expect(await page.locator("input").count()).toBe(1);
    expect(await page.context().cookies()).toEqual([]);
    const contacted = new Set(requests.filter((url) => !/^(data|blob):/.test(url)).map((url) => new URL(url).origin));
    expect([...contacted]).toEqual([sites[site]]);
    expect(problems).toEqual([]);
    await page.context().close();
  });
});
