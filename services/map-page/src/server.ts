/**
 * The read-only map page: map tiles, place search and routes from one offline pack.
 *
 * It uses OpenStreetMap data only. It has no accounts, sets no cookie and is given no
 * database address, so it cannot show anything from the proprietary database.
 */
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import Fastify, { type FastifyInstance } from "fastify";
import { Pack, type Point } from "./pack.ts";
import { findRoute, isMode, NoRouteError } from "./route.ts";

export const PUBLIC = join(dirname(fileURLToPath(import.meta.url)), "../public");
export const VENDOR = dirname(createRequire(import.meta.url).resolve("maplibre-gl/dist/maplibre-gl.css"));
const TYPES = { html: "text/html", css: "text/css", js: "text/javascript", mjs: "text/javascript" };

export const VENDOR_FILES = ["maplibre-gl.css", "maplibre-gl.mjs", "maplibre-gl-worker.mjs"];

/** The only files that are served. */
const FILES: Record<string, string> = {
  "/": join(PUBLIC, "index.html"),
  "/page.css": join(PUBLIC, "page.css"),
  "/page.js": join(PUBLIC, "page.js"),
  "/style.js": join(PUBLIC, "style.js"),
  "/data.js": join(PUBLIC, "data.js"),
  ...Object.fromEntries(
    VENDOR_FILES.map(
      (name) => [`/vendor/${name}`, join(VENDOR, name)],
    ),
  ),
};

/** The browser itself refuses to contact any other machine. */
const HEADERS = {
  "content-security-policy":
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; worker-src 'self'; " +
    "img-src 'self' data: blob:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
  "referrer-policy": "no-referrer",
  "x-content-type-options": "nosniff",
};

/** The names of this machine. A page of another site cannot reach the server under its own name. */
const THIS_MACHINE = /^(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?$/;

/** A parameter that is given twice arrives as a list. Only a single value is read. */
const one = (value: unknown): string | undefined => (typeof value === "string" ? value : undefined);

/** "lon,lat" in plain decimals. A program that writes a number in full gives up to 22 of them. */
export function parsePoint(text: string | undefined): Point | undefined {
  const match = /^(-?\d{1,3}(?:\.\d{1,22})?),(-?\d{1,2}(?:\.\d{1,22})?)$/.exec(text ?? "");
  return match ? [Number(match[1]), Number(match[2])] : undefined;
}

export function buildPageServer(packFolder: string, routingUrl: string): FastifyInstance {
  const pack = new Pack(packFolder);
  const app = Fastify({ logger: false });
  app.addHook("onClose", async () => pack.close());
  app.addHook("onRequest", async (request, reply) => {
    reply.headers(HEADERS);
    if (!THIS_MACHINE.test(request.headers.host ?? "")) return reply.code(403).send({ error: "forbidden" });
  });

  for (const [path, file] of Object.entries(FILES)) {
    const body = readFileSync(file);
    const type = TYPES[file.split(".").at(-1) as keyof typeof TYPES];
    app.get(path, async (_request, reply) => reply.type(`${type}; charset=utf-8`).send(body));
  }

  app.get("/pack.json", async () => {
    const { title, version, data_timestamp, bounds, center, licences } = pack.manifest;
    return { title, version, data_timestamp, bounds, center, licences, tiles: `tiles/{z}/{x}/{y}?v=${version}` };
  });

  app.get<{ Params: { z: string; x: string; y: string } }>("/tiles/:z/:x/:y", async (request, reply) => {
    const texts = [request.params.z, request.params.x, request.params.y];
    // Whole numbers in plain digits only. Number() alone also reads "1e1", "0x0e" and a blank.
    if (!texts.every((text) => /^\d{1,8}$/.test(text))) return reply.code(400).send();
    const [zoom, column, row] = texts.map(Number) as [number, number, number];
    if (zoom > 14) return reply.code(400).send();
    const tile = pack.tile(zoom, column, row);
    if (!tile) return reply.code(204).send();
    return reply
      .headers({ "content-encoding": "gzip", "cache-control": "max-age=86400" })
      .type("application/x-protobuf")
      .send(Buffer.from(tile));
  });

  app.get<{ Querystring: { q?: unknown } }>("/search", async (request) => ({
    results: pack.search((one(request.query.q) ?? "").slice(0, 100)),
  }));

  app.get<{ Querystring: { from?: unknown; to?: unknown; mode?: unknown } }>("/route", async (request, reply) => {
    const { from: fromText, to: toText, mode = "car" } = request.query;
    const [from, to] = [parsePoint(one(fromText)), parsePoint(one(toText))];
    if (!from || !to || typeof mode !== "string" || !isMode(mode) || !pack.contains(from) || !pack.contains(to)) {
      return reply.code(400).send({ error: "bad-request" });
    }
    try {
      return await findRoute(routingUrl, from, to, mode, pack.manifest.instruction_language);
    } catch (error) {
      if (error instanceof NoRouteError) return reply.code(404).send({ error: "no-route" });
      console.error(`route failed: ${(error as Error).message}`);
      return reply.code(502).send({ error: "routing-unavailable" });
    }
  });
  return app;
}
