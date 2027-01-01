/**
 * Writes the map page as plain files: map tiles, places and a few routes calculated now.
 * The result needs no server program. Its routes are marked as samples.
 */
import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { gunzipSync } from "node:zlib";
import { Pack } from "./pack.ts";
import { findRoute } from "./route.ts";
import { PUBLIC, VENDOR, VENDOR_FILES } from "./server.ts";
import { setting } from "./setting.ts";

const out = setting("NAVMAP_OUT");
const pack = new Pack(setting("NAVMAP_PACK"));
const { title, version, data_timestamp, bounds, center, licences, samples, instruction_language } = pack.manifest;

let [files, bytes] = [0, 0];
function write(name: string, body: Uint8Array | string): void {
  const path = join(out, name);
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, body);
  files += 1;
  bytes += Buffer.byteLength(body);
}

for (const name of ["index.html", "page.css", "page.js", "style.js", "search.js"]) {
  mkdirSync(out, { recursive: true });
  copyFileSync(join(PUBLIC, name), join(out, name));
}
copyFileSync(join(PUBLIC, "data-static.js"), join(out, "data.js"));
mkdirSync(join(out, "vendor"));
for (const name of VENDOR_FILES) copyFileSync(join(VENDOR, name), join(out, "vendor", name));

// Uncompressed, because a plain file server does not say that a file is compressed. An area
// without any object gets an empty file, so that the browser does not report it as missing.
for (const { zoom, column, row } of pack.tilesInBounds()) {
  const tile = pack.tile(zoom, column, row);
  write(`tiles/${zoom}/${column}/${row}.pbf`, tile ? gunzipSync(tile) : "");
}

const routes = [];
for (const text of samples) {
  const end = pack.search(text)[0];
  if (!end) throw new Error(`no place found for the sample "${text}"`);
  const route = await findRoute(setting("NAVMAP_ROUTING_URL"), center, [end.lon, end.lat], "car", instruction_language);
  routes.push({ end, route });
}
write("samples.json", JSON.stringify(routes));
write("places.json", JSON.stringify(pack.items()));
write("pack.json", JSON.stringify({
  title, version, data_timestamp, bounds, center, licences,
  tiles: "tiles/{z}/{x}/{y}.pbf", calculated_at: new Date().toISOString(),
}));
pack.close();
console.log(`static page: ${files} data files, ${(bytes / 1e6).toFixed(1)} MB, ${routes.length} sample routes`);
