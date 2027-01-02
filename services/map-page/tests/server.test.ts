import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { afterAll, beforeAll, describe, expect, test } from "vitest";
import { searchItems } from "../public/search.js";
import { Pack } from "../src/pack.ts";
import { buildPageServer, parsePoint } from "../src/server.ts";
import { fakeRouting, MANIFEST, tinyPack } from "./tiny-pack.ts";

const folder = tinyPack();
const routing = await fakeRouting();
const app = buildPageServer(folder, routing.url);
const pack = new Pack(folder);
beforeAll(async () => void (await app.ready()));
afterAll(async () => {
  await app.close();
  pack.close();
  routing.server.close();
});
const names = (text: string) => pack.search(text).map((item) => item.name);

describe("search", () => {
  test("a landmark comes before a bus stop that is named after it", () => {
    expect(names("cathédrale")[0]).toBe("Cathédrale de l'Immaculée-Conception");
  });
  test("accents, capitals, small words and apostrophes do not matter", () => {
    for (const text of ["MUSEE NATIONAL", "le musée national", "musé nat"]) expect(names(text)).toEqual(["Musée National"]);
    for (const text of ["nkrumah", "n'krumah", "n’krumah", "avenue kwame"]) expect(names(text)).toHaveLength(1);
  });
  test("signs that mean something to the search index are only text", () => {
    for (const text of ['"', "a* OR b", "NEAR(x y)", "name:yalgado", "%", "", "  ", "-yalgado"]) {
      expect(() => pack.search(text), text).not.toThrow();
    }
    expect(names("rien de tel")).toEqual([]);
  });
  test("the static page finds the same as the server", () => {
    for (const text of ["cathédrale", "musee", "nkrumah", "n 4", "516 avenue", "paspanga", "yalgado", "avenue", "x"]) {
      expect(searchItems(pack.items(), text), text).toEqual(pack.search(text));
    }
  });
});

describe("server", () => {
  test("it only answers reading requests for known files and lets the page contact nothing else", async () => {
    const home = await app.inject("/");
    expect(home.statusCode).toBe(200);
    expect(home.headers["content-security-policy"]).toContain("default-src 'none'");
    expect(home.headers["content-security-policy"]).not.toMatch(/https?:|unsafe|\*/);
    expect(home.headers["set-cookie"]).toBeUndefined();
    for (const path of ["/page.js", "/data.js", "/style.js", "/page.css", "/vendor/maplibre-gl.mjs",
      "/vendor/maplibre-gl-worker.mjs", "/vendor/maplibre-gl.css"]) {
      expect((await app.inject(path)).statusCode, path).toBe(200);
    }
    for (const path of ["/manifest.json", "/search.sqlite", "/../package.json", "/vendor/../../package.json",
      "/vendor/%2e%2e/%2e%2e/package.json", "/data-static.js", "/search.js"]) {
      expect((await app.inject(path)).statusCode, path).toBe(404);
    }
    for (const method of ["POST", "PUT", "DELETE"] as const) {
      expect((await app.inject({ method, url: "/search?q=musee" })).statusCode).toBe(404);
    }
  });
  test("it answers under the names of this machine only", async () => {
    // Otherwise a page of another site could read the answers, by giving its own name this machine's address.
    expect((await app.inject("/search?q=musee&q=yalgado")).json()).toEqual({ results: [] });
    const asked = (host: string) => app.inject({ url: "/search?q=musee", headers: { host } });
    for (const host of ["127.0.0.1:8123", "localhost:8123", "localhost", "[::1]:8123"]) {
      expect((await asked(host)).statusCode, host).toBe(200);
    }
    for (const host of ["evil.example", "evil.example:8123", "127.0.0.1.evil.example", "localhost.evil.example:80"]) {
      const answer = await asked(host);
      expect(answer.statusCode, host).toBe(403);
      expect(answer.body).not.toContain("Musée");
    }
  });
  test("tiles", async () => {
    const tile = await app.inject("/tiles/14/8122/7624");
    expect(tile.statusCode).toBe(200);
    expect(tile.headers["content-encoding"]).toBe("gzip");
    expect((await app.inject("/tiles/14/1/1")).statusCode).toBe(204);
    for (const bad of ["/tiles/15/1/1", "/tiles/a/1/1", "/tiles/3/-1/1", "/tiles/3/1.5/1", "/tiles/1e1/1/1",
      "/tiles/0x0e/8122/7624", "/tiles/14/%20/1", "/tiles/14/8122/123456789"]) {
      expect((await app.inject(bad)).statusCode, bad).toBe(400);
    }
  });
  test("a position is read in plain decimals, however many a program writes", () => {
    expect(parsePoint("-1.5268543875,12.361965487500001")).toEqual([-1.5268543875, 12.361965487500001]);
    const [small, negative] = [1.2345678901234567e-6, -0.012345678901234568];
    expect(`${small},${negative}`).toBe("0.0000012345678901234567,-0.012345678901234568");
    expect(parsePoint(`${small},${negative}`)).toEqual([small, negative]);
    expect(parsePoint("-1,12")).toEqual([-1, 12]);
    const bad = ["1e-7,12.3", "-1.5,12.3,4", "-1.5;12.3", "1234,12", "-1.5,123", "-1.,12", " -1.5,12.3",
      `-1.${"1".repeat(23)},12`, "", undefined];
    for (const text of bad) expect(parsePoint(text), String(text)).toBeUndefined();
  });
  test("routes", async () => {
    const url = "/route?from=-1.5197,12.3714&to=-1.5061,12.3835";
    const route = (await app.inject(`${url}&mode=foot`)).json();
    expect(route).toMatchObject({ distance_m: 4200, duration_s: 540, language: "fr-FR" });
    expect(route.line).toEqual([[-1.52, 12.37], [-1.51, 12.38]]);
    expect(routing.asked.at(-1)).toMatchObject({ costing: "pedestrian", language: "fr-FR" });
    // A found place can be routed to exactly as the search returns it.
    const found = pack.search("yalgado")[0]!;
    expect(String(found.lat).split(".")[1]!.length).toBeGreaterThan(9);
    expect((await app.inject(`/route?from=-1.5197,12.3714&to=${found.lon},${found.lat}`)).statusCode).toBe(200);
    const before = routing.asked.length;
    for (const bad of ["/route", "/route?from=1,2&to=3,4", `${url}&mode=plane`, `${url}&mode=toString`,
      "/route?from=-1.5;12.3&to=-1.5,12.3", "/route?from=1e-7,12.3&to=-1.5,12.3",
      // A parameter given twice is not put together into one value.
      "/route?from=-1.5197&from=12.3714&to=-1.5061,12.3835", `${url}&to=-1.51,12.38`, `${url}&mode=car&mode=foot`]) {
      expect((await app.inject(bad)).statusCode, bad).toBe(400);
    }
    expect(routing.asked.length).toBe(before);
    routing.answer.status = 400;
    expect((await app.inject(url)).statusCode).toBe(404);
    routing.answer.status = 503;
    expect((await app.inject(url)).statusCode).toBe(502);
    routing.answer.status = 200;
  });
  test("the map style is valid and uses the pack's tiles and attribution", async () => {
    Object.assign(globalThis, { document: { baseURI: "http://127.0.0.1/" } });
    const { mapStyle } = await import("../public/style.js");
    const style = mapStyle({ ...MANIFEST, tiles: "tiles/{z}/{x}/{y}" });
    expect(validateStyleMin(style as never)).toEqual([]);
    expect(style.sources.base.tiles).toEqual(["http://127.0.0.1/tiles/{z}/{x}/{y}"]);
    expect(style.sources.base.attribution).toContain("© OpenStreetMap contributors");
    // No house number is drawn, whoever wrote it: the tiles have them from zoom 14.
    expect(style.layers.filter((layer: { "source-layer"?: string }) => layer["source-layer"] === "housenumber")).toEqual([]);
    Reflect.deleteProperty(globalThis, "document");
  });
});
