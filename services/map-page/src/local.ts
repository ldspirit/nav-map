/** What every page that runs on this machine has in common: who may ask, and what is served. */
import { readFileSync } from "node:fs";
import type { FastifyInstance } from "fastify";
import type { Pack } from "./pack.ts";

const TYPES = { html: "text/html", css: "text/css", js: "text/javascript", mjs: "text/javascript", json: "application/json" };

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

export function onlyThisMachine(app: FastifyInstance, more: Record<string, string> = {}): void {
  app.addHook("onRequest", async (request, reply) => {
    reply.headers({ ...HEADERS, ...more });
    if (!THIS_MACHINE.test(request.headers.host ?? "")) return reply.code(403).send({ error: "forbidden" });
  });
}

/** Serves these text files and no others. They are read once, at the start. */
export function serveFiles(app: FastifyInstance, files: Record<string, string>): void {
  for (const [path, file] of Object.entries(files)) {
    const body = readFileSync(file, "utf8");
    const type = TYPES[file.split(".").at(-1) as keyof typeof TYPES];
    app.get(path, async (_request, reply) => reply.type(`${type}; charset=utf-8`).send(body));
  }
}

/** The pack's description and its map tiles. */
export function serveMap(app: FastifyInstance, pack: Pack): void {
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
}
