// @vitest-environment jsdom
/** The real page with its real server, without a browser; and who the server answers. */
import { spawn } from "node:child_process";
import { once } from "node:events";
import { readFileSync, writeFileSync } from "node:fs";
import { networkInterfaces } from "node:os";
import { join } from "node:path";
import { afterAll, beforeEach, describe, expect, test, vi } from "vitest";
import { tinyPack } from "../../map-page/tests/tiny-pack.ts";
import { buildPageServer } from "../../map-page/src/server.ts";
import { joinLines } from "../public/overlay.js";
import { buildPreviewServer } from "../src/server.ts";
import type { Map as FakeMap } from "./fake-maplibre.ts";
import { quietly } from "./quiet.ts";
import { MARK, tinyExport } from "./tiny-export.ts";

const pack = tinyPack();
const folder = tinyExport();
writeFileSync(join(folder, "check-entrances-first.csv"), "private");
const app = buildPreviewServer(folder, pack);
const html = readFileSync(`${import.meta.dirname}/../public/index.html`, "utf8");
afterAll(() => app.close());

const $ = (id: string) => document.getElementById(id)!;
const text = (id: string) => $(id).textContent!.replace(/\s+/g, " ").trim();
const shown = (id: string) => !$(id).closest("[hidden]");
const drawn = () => (globalThis as unknown as { previewmap: FakeMap }).previewmap;
const opened = (key: string) => vi.waitFor(() => expect(document.body.dataset["district"]).toBe(key));

async function open(hash = ""): Promise<void> {
  vi.resetModules();
  vi.stubGlobal("fetch", async (path: string) => {
    const answer = await app.inject(`/${path}`);
    return new Response(answer.body, { status: answer.statusCode });
  });
  document.documentElement.innerHTML = html.replace(/<script.*<\/script>/s, "");
  delete document.body.dataset["district"];
  history.replaceState(null, "", `/${hash}`);
  await import("../public/page.js" as string);
}

describe("page", () => {
  beforeEach(() => open());

  test("the test-data label is on the page before any data is loaded, and nothing hides it", async () => {
    document.documentElement.innerHTML = html;
    expect(text("label")).toMatch(/^DONNÉES DE TEST .*sans valeur officielle/);
    expect(document.title).toMatch(/^DONNÉES DE TEST/);
    expect(document.querySelector("main .mark")!.textContent).toBe("DONNÉES DE TEST");
    expect($("label").querySelector("button")).toBeNull();
    const script = readFileSync(`${import.meta.dirname}/../public/page.js`, "utf8");
    expect(script).not.toMatch(/"label"|\.mark/);
  });

  test("names and numbers are drawn, and each district shows where its position comes from", async () => {
    const { data, layers } = drawn();
    expect(layers).not.toContain("building");
    // The last one gets its place on the map first: names before numbers, ours before the others.
    const order = ["poi-name", "own-number", "street-name", "own-street-name"].map((id) => layers.indexOf(id));
    expect(order[0]).toBeGreaterThan(0);
    expect(order).toEqual(order.toSorted((a, b) => a - b));
    expect(data["own-streets"]!.features.map((f) => f.properties)).toEqual([
      { name: "Rue du Modèle", generated: true }, { name: "Avenue <b>Inventée</b>", generated: false }]);
    expect(data["own-streets"]!.features[0]!.geometry.coordinates).toHaveLength(3); // two roads, one line
    expect(data["own-numbers"]!.features.map((f) => f.properties["number"])).toEqual(["1", "12A"]);
    expect(data["own-buildings"]!.features.map((f) => f.properties["state"])).toEqual(
      ["reserved", "reserved", "reserved", "review", "no_number"]);
    expect(text("position")).toBe("2 rues, 2 numéros. Position : a box round invented names");
    document.querySelector<HTMLButtonElement>("#districts [data-key=second-2]")!.click();
    await opened("second-2");
    expect($("position").querySelector("q")!.textContent).toBe(MARK);
    expect(drawn().data["own-streets"]!.features[0]!.properties["name"]).toBe("Impasse du Modèle");
    expect(text("sources")).toMatch(/Open Buildings.*OpenStreetMap contributors/);
  });

  test("a property says its address, that the number is reserved, and how sure the grouping is", () => {
    drawn().click("building-fill", 0);
    expect(shown("place")).toBe(true);
    expect(text("address")).toBe("1 Rue du Modèle");
    expect(text("facts")).toContain("Numéro réservé");
    expect(text("facts")).toContain("Nom de rue produit automatiquement");
    expect(text("facts")).toContain("Bâtiments : 2. Confiance du regroupement : 11 %");
    expect(location.hash).toBe("#first/0");
    drawn().click("building-fill", 1);
    expect(text("address")).toBe("12A Avenue <b>Inventée</b>"); // text, never markup
    expect(text("facts")).toContain("Nom de rue d’OpenStreetMap");
    drawn().click("building-fill", 2);
    expect(text("address")).toBe("Sans numéro");
    expect(text("facts")).toContain("à vérifier");
    $("close").click();
    expect(shown("place")).toBe(false);
  });

  test("a line of a check list opens its property; a wrong one opens the district", async () => {
    await open("#second-2/1");
    await opened("second-2");
    expect(text("address")).toBe("12A Avenue <b>Inventée</b>");
    expect(drawn().view).toEqual({ center: [-1.46, 12.35], zoom: 18 });
    for (const wrong of ["#first/99", "#nowhere/1", "#first/x"]) {
      await open(wrong);
      await opened("first");
      expect(shown("place"), wrong).toBe(wrong === "#nowhere/1");
    }
  });
});

describe("roads that form one street", () => {
  test("are joined whichever way they were drawn", () => {
    const [a, b, c] = [[0, 0], [1, 0], [2, 0]];
    for (const lines of [[[a, b], [b, c]], [[a, b], [c, b]], [[b, a], [b, c]], [[b, a], [c, b]]]) {
      const before = JSON.stringify(lines);
      expect(joinLines(lines)).toEqual([[a, b, c]]);
      expect(JSON.stringify(lines)).toBe(before);
    }
    expect(joinLines([[a, b], [c, [3, 0]]])).toHaveLength(2);
  });
});

describe("server", () => {
  test("serves the labelled files and nothing else of the folder", async () => {
    for (const path of ["/", "/page.js", "/layers.js", "/overlay.js", "/style.js", "/data/preview.json", "/data/own-first.json",
      "/data/osm-second-2.json", "/pack.json", "/vendor/maplibre-gl.mjs"]) {
      const answer = await app.inject(path);
      expect(answer.statusCode, path).toBe(200);
      expect(answer.headers["cache-control"], path).toBe("no-store");
      expect(answer.headers["x-robots-tag"], path).toBe("noindex, nofollow");
      expect(answer.headers["content-security-policy"]).toContain("default-src 'none'");
    }
    for (const path of ["/data/check-entrances-first.csv", "/check-entrances-first.csv", "/data/", "/data/../package.json",
      "/search?q=musee", "/route"]) {
      expect((await app.inject(path)).statusCode, path).toBe(404);
    }
  });

  test("refuses every name but this machine's", async () => {
    for (const host of ["evil.example", "192.168.1.20:8790", "127.0.0.1.evil.example", "bigbro:8790"]) {
      const answer = await app.inject({ url: "/data/own-first.json", headers: { host } });
      expect(answer.statusCode, host).toBe(403);
      expect(answer.body).toBe('{"error":"forbidden"}');
    }
    expect((await app.inject({ url: "/", headers: { host: "localhost:8790" } })).statusCode).toBe(200);
  });

  test("does not start with data that is not labelled as test data", () => {
    for (const name of ["preview.json", "own-second-2.json"]) {
      for (const label of [undefined, "données", ""]) {
        expect(() => buildPreviewServer(tinyExport((all) => (all[name].label = label)), pack)).toThrow("not labelled");
      }
    }
    const climbing = tinyExport((all) => (all["preview.json"].districts[0].key = "../x"));
    expect(() => buildPreviewServer(climbing, pack)).toThrow("wrong key");
  });

  test("listens on this machine's own address only", async () => {
    const program = spawn("node", [join(import.meta.dirname, "../src/main.ts")], {
      env: { PATH: process.env["PATH"], NAVMAP_PREVIEW: folder, NAVMAP_PACK: pack, NAVMAP_PORT: "0" },
      stdio: ["ignore", "pipe", "inherit"],
    });
    try {
      const [first] = (await once(program.stdout, "data")) as [Buffer];
      const port = /http:\/\/127\.0\.0\.1:(\d+)/.exec(first.toString())![1];
      const ask = (host: string) => fetchReal(`http://${host}:${port}/data/own-first.json`).then((a) => a.status, () => "refused");
      expect(await ask("127.0.0.1")).toBe(200);
      // This is how another machine would arrive: over the network address. Nobody listens there.
      const network = Object.values(networkInterfaces()).flat().filter((one) => one!.family === "IPv4" && !one!.internal);
      expect(network.length).toBeGreaterThan(0);
      for (const { address } of network as { address: string }[]) expect(await ask(address), address).toBe("refused");
      console.log(`network addresses tried: ${network.length}`);
    } finally {
      program.kill("SIGTERM");
    }
  });

  test("the public map page knows nothing of it", async () => {
    const page = buildPageServer(pack, "http://127.0.0.1:1");
    for (const path of ["/data/preview.json", "/data/own-first.json", "/overlay.js", "/own-first.json"]) {
      expect((await page.inject(path)).statusCode, path).toBe(404);
    }
    await page.close();
  });
});

test("a failure of the tests on the real export shows no private value", async () => {
  const secret = "12A Rue du Secret";
  for (const fail of [() => JSON.parse(`{"name": ${secret}}`), () => { throw new TypeError(secret); },
    async () => { throw Object.assign(new Error(secret), { name: secret }); }, () => { throw secret; }]) {
    const error = await quietly(fail)().catch((caught: unknown) => caught) as Error;
    expect(error).toBeInstanceOf(Error);
    expect(`${error.name} ${error.message} ${error.stack} ${JSON.stringify(error)} ${error.cause}`).not.toContain("Secret");
    expect(error.message).toMatch(/Error at /);
  }
  await expect(quietly(() => { expect(1).toBe(2); })()).rejects.toThrow("expected 1 to be 2");
});

const fetchReal = globalThis.fetch;
