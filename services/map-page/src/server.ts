/**
 * The read-only map page: map tiles, place search and routes from one offline pack.
 *
 * It uses OpenStreetMap data only. It has no accounts, sets no cookie and is given no
 * database address, so it cannot show anything from the proprietary database.
 */
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import Fastify, { type FastifyInstance } from "fastify";
import { onlyThisMachine, serveFiles, serveMap } from "./local.ts";
import { Pack, type Point } from "./pack.ts";
import { findRoute, isMode, NoRouteError } from "./route.ts";

export const PUBLIC = join(dirname(fileURLToPath(import.meta.url)), "../public");
export const VENDOR = dirname(createRequire(import.meta.url).resolve("maplibre-gl/dist/maplibre-gl.css"));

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
  onlyThisMachine(app);
  serveFiles(app, FILES);
  serveMap(app, pack);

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
