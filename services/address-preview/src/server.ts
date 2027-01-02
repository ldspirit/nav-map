/**
 * The private preview of generated street names and house numbers (milestone 4).
 *
 * It is a program of its own, apart from the public map page, which knows nothing about it.
 * It reads the files of one export, has no database address, and answers this machine only.
 */
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import Fastify, { type FastifyInstance } from "fastify";
import { onlyThisMachine, serveFiles, serveMap } from "../../map-page/src/local.ts";
import { Pack } from "../../map-page/src/pack.ts";
import { PUBLIC as MAP_PAGE, VENDOR, VENDOR_FILES } from "../../map-page/src/server.ts";
import { dataFiles } from "./data.ts";

export const PUBLIC = join(dirname(fileURLToPath(import.meta.url)), "../public");

export function buildPreviewServer(exportFolder: string, packFolder: string): FastifyInstance {
  const data = dataFiles(exportFolder);
  const pack = new Pack(packFolder);
  const app = Fastify({ logger: false });
  app.addHook("onClose", async () => pack.close());
  // Nothing of it stays in the browser's files either, and no search engine may list it.
  onlyThisMachine(app, { "cache-control": "no-store", "x-robots-tag": "noindex, nofollow" });
  serveFiles(app, {
    "/": join(PUBLIC, "index.html"),
    ...Object.fromEntries(["page.css", "page.js", "layers.js", "overlay.js"].map((name) => [`/${name}`, join(PUBLIC, name)])),
    "/style.js": join(MAP_PAGE, "style.js"),
    ...Object.fromEntries(VENDOR_FILES.map((name) => [`/vendor/${name}`, join(VENDOR, name)])),
    ...data,
  });
  serveMap(app, pack);
  return app;
}
