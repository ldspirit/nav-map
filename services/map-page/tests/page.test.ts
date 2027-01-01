// @vitest-environment jsdom
/** Runs the real page with the real server, without a browser: what it asks, says and draws. */
import { readFileSync } from "node:fs";
import { afterAll, beforeEach, describe, expect, test, vi } from "vitest";
import { Pack } from "../src/pack.ts";
import { buildPageServer } from "../src/server.ts";
import type { Map as FakeMap } from "./fake-maplibre.ts";
import { fakeRouting, MANIFEST, tinyPack } from "./tiny-pack.ts";

const folder = tinyPack();
const routing = await fakeRouting();
const app = buildPageServer(folder, routing.url);
const pack = new Pack(folder);
const html = readFileSync(`${import.meta.dirname}/../public/index.html`, "utf8");
afterAll(async () => {
  await app.close();
  pack.close();
  routing.server.close();
});

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const text = (id: string) => $(id).textContent?.replace(/\s+/g, " ").trim();
const shown = (id: string) => !$(id).closest("[hidden]");
const until = (check: () => void) => vi.waitFor(check, { timeout: 3000 });
const results = () => [...document.querySelectorAll<HTMLButtonElement>("#results button")];
let paths: string[];
/** The map that the page itself made. */
const drawn = () => (globalThis as unknown as { navmap: FakeMap }).navmap;
const realFetch = globalThis.fetch;

async function open(answer: (path: string) => Promise<Response>): Promise<void> {
  vi.resetModules();
  paths = [];
  vi.stubGlobal("fetch", (path: string, options?: RequestInit) => {
    // The server runs in the same process and asks the routing service itself.
    if (path.startsWith(routing.url)) return realFetch(path, options);
    paths.push(path);
    return answer(path);
  });
  document.documentElement.innerHTML = html.replace(/<script.*<\/script>/s, "");
  delete document.body.dataset["map"];
  delete document.body.dataset["route"];
  await import("../public/page.js" as string);
  await until(() => expect(document.body.dataset["map"]).toBe("ready"));
}
const fromServer = async (path: string): Promise<Response> => {
  const answer = await app.inject(`/${path}`);
  return new Response(answer.body, { status: answer.statusCode });
};
async function type(words: string): Promise<void> {
  const box = $<HTMLInputElement>("query");
  box.value = words;
  box.dispatchEvent(new Event("input"));
  await until(() => expect(shown("results")).toBe(true));
}

describe("with live routing", () => {
  beforeEach(() => open(fromServer));

  test("a landmark is found by name and the route to it is drawn", async () => {
    await type("yalgado");
    await until(() => expect(results()).toHaveLength(1));
    // A name from the map data is text, never markup.
    expect(results()[0]?.firstChild?.textContent).toBe("CHU <b>Yalgado</b>");
    expect(results()[0]?.querySelector("small")?.textContent).toBe("Hôpital · Paspanga");
    results()[0]?.click();
    await until(() => expect(document.body.dataset["route"]).toBe("drawn"));
    // The place has thirteen decimals and more. The page asks with six: about ten centimetres.
    expect(paths.at(-1)).toBe("route?from=-1.519700,12.371400&to=-1.506123,12.383512&mode=car");
    expect(drawn().data["route"]?.geometry?.coordinates).toEqual([[-1.52, 12.37], [-1.51, 12.38]]);
    expect(text("summary")).toMatch(/^4,2 km · 9 min/);
    expect([...$("steps").children].map((step) => step.textContent)).toEqual(
      ["Conduisez vers le nord. 4,2 km", "Vous êtes arrivé."]);
    expect(shown("sample") || shown("demo")).toBe(false);
    const order = ["route", "poi-name", "street-name", "town-name"].map((id) => drawn().layers.indexOf(id));
    expect(order).toEqual([...order].sort((a, b) => a - b));
  });

  test("the start and the way of travelling can be changed, and the route closed", async () => {
    await type("yalgado");
    await until(() => expect(results()).toHaveLength(1));
    results()[0]?.click();
    await until(() => expect(document.body.dataset["route"]).toBe("drawn"));
    $("change-start").click();
    drawn().fire("click", { lngLat: { lng: -3, lat: 12.3 } });
    expect(text("notice")).toContain("hors de la carte");
    // A tap gives a position with all the decimals a number can hold. The page keeps six.
    drawn().fire("click", { lngLat: { lng: -1.5512345678912345, lat: 12.351234567891234 } });
    await until(() => expect(paths.at(-1)).toContain("from=-1.551235,12.351235&"));
    document.querySelector<HTMLButtonElement>('[data-mode="foot"]')?.click();
    await until(() => expect(paths.at(-1)).toContain("mode=foot"));
    await until(() => expect(document.body.dataset["route"]).toBe("drawn"));
    $("close").click();
    expect(shown("trip")).toBe(false);
    expect(drawn().data["route"]?.features).toEqual([]);
  });

  test("it says so when nothing is found, no road leads there or the service is silent", async () => {
    await type("zzz");
    await until(() => expect(text("results")).toContain("Aucun lieu trouvé"));
    for (const [status, message] of [[400, "Aucun itinéraire trouvé"], [503, "ne répond pas"]] as const) {
      routing.answer.status = status;
      await type("yalgado");
      await until(() => expect(results()).toHaveLength(1));
      results()[0]?.click();
      await until(() => expect(text("summary")).toContain(message));
    }
    routing.answer.status = 200;
  });
});

test("a slow old search does not replace a newer one", async () => {
  let release = () => {};
  await open(async (path) => {
    if (path.includes("musee")) await new Promise<void>((done) => (release = done));
    return fromServer(path);
  });
  $<HTMLInputElement>("query").value = "musee";
  $("query").dispatchEvent(new Event("input"));
  await until(() => expect(paths.at(-1)).toContain("musee"));
  await type("yalgado");
  await until(() => expect(results()[0]?.textContent).toContain("Yalgado"));
  release();
  await new Promise((done) => setTimeout(done, 50));
  expect(results()[0]?.textContent).toContain("Yalgado");
});

test("the static page shows its routes as samples and offers nothing it cannot do", async () => {
  const end = pack.search("yalgado")[0];
  const route = (await app.inject("/route?from=-1.5197,12.3714&to=-1.5061,12.3835")).json();
  const files: Record<string, unknown> = {
    "pack.json": { ...MANIFEST, tiles: "tiles/{z}/{x}/{y}.pbf", calculated_at: "2027-01-01T12:00:00Z" },
    "places.json": pack.items(), "samples.json": [{ end, route }],
  };
  vi.doMock("../public/data.js", () => import("../public/data-static.js" as string));
  await open(async (path) => Response.json(files[path]));
  expect(shown("demo")).toBe(true);
  $("show-samples").click();
  expect(results()).toHaveLength(1);
  results()[0]?.click();
  await until(() => expect(document.body.dataset["route"]).toBe("drawn"));
  expect(shown("sample")).toBe(true);
  expect(text("sample")).toMatch(/^Trajet d’exemple, calculé le 1 janvier 2027\. Ce n’est pas un itinéraire en direct\.$/);
  expect(shown("change-start")).toBe(false);
  expect(document.querySelector<HTMLElement>(".modes")?.hidden).toBe(true);
  await type("cathédrale");
  await until(() => expect(results()[0]?.textContent).toContain("Immaculée"));
  results()[0]?.click();
  await until(() => expect(text("summary")).toBe("Pas de trajet d’exemple vers ce lieu."));
  expect(shown("sample")).toBe(false);
  expect(drawn().data["route"]?.features).toEqual([]);
  expect(new Set(paths)).toEqual(new Set(Object.keys(files)));
  vi.doUnmock("../public/data.js");
});
