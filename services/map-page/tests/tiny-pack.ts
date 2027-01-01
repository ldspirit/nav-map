/** A very small invented pack, so that the page's own tests need no download. */
import { mkdtempSync, writeFileSync } from "node:fs";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { gzipSync } from "node:zlib";

const PLACES: [kind: string, category: string, name: string, other: string, lon: number, lat: number, weight: number][] = [
  ["place", "highway=bus_stop", "La cathédrale", "", -1.5277, 12.3624, 0],
  ["place", "amenity=place_of_worship", "Cathédrale de l'Immaculée-Conception", "", -1.5269, 12.362, 5],
  ["place", "tourism=museum", "Musée National", "", -1.4732, 12.3757, 8],
  ["place", "tourism=museum", "Musée National", "", -1.4724, 12.3776, 8],
  ["street", "highway=primary", "Avenue Kwamé N'Krumah", "N 4; Avenue Kwamé NKrumah", -1.5183, 12.3644, 4],
  // Many decimals, as in a pack that was built before positions were rounded.
  ["place", "amenity=hospital", "CHU <b>Yalgado</b>", "", -1.5061234567891, 12.383512345678901, 9],
  ["address", "address", "516 Avenue Kennedy", "", -1.5103, 12.3679, 3],
];

export const MANIFEST = {
  title: "Ouagadougou", version: "test", data_timestamp: "2026-01-01T00:00:00Z", instruction_language: "fr-FR",
  bounds: [-1.72, 12.22, -1.33, 12.52], center: [-1.5197, 12.3714], samples: ["yalgado"],
  licences: [{ attribution: "© OpenStreetMap contributors", url: "https://www.openstreetmap.org/copyright" }],
};

export function tinyPack(): string {
  const folder = mkdtempSync(join(tmpdir(), "pack-"));
  writeFileSync(join(folder, "manifest.json"), JSON.stringify(MANIFEST));
  const tiles = new DatabaseSync(join(folder, "map.mbtiles"));
  tiles.exec("create table tiles (zoom_level integer, tile_column integer, tile_row integer, tile_data blob)");
  // Web row 7624 at zoom 14 is row 8759 counted from the south.
  tiles.prepare("insert into tiles values (14, 8122, 8759, ?)").run(gzipSync("tile"));
  tiles.close();
  const search = new DatabaseSync(join(folder, "search.sqlite"));
  search.exec(`create table item (id integer primary key, kind text, category text, name text, other_names text,
      district text, lon real, lat real, weight integer, osm text);
    create virtual table item_text using fts5 (name, other_names, district, content = 'item', content_rowid = 'id',
      prefix = '2 3', tokenize = 'unicode61 remove_diacritics 2')`);
  const add = search.prepare("insert into item values (?, ?, ?, ?, ?, 'Paspanga', ?, ?, ?, ?)");
  PLACES.forEach(([kind, category, name, other, lon, lat, weight], index) =>
    add.run(index + 1, kind, category, name, other, lon, lat, weight, `node/${index + 1}`));
  search.exec("insert into item_text (item_text) values ('rebuild')");
  search.close();
  return folder;
}

/** Answers like the routing service: a line from (-1.52, 12.37) to (-1.51, 12.38). */
export async function fakeRouting(): Promise<{ url: string; asked: any[]; server: Server; answer: { status: number } }> {
  const asked: any[] = [];
  const answer = { status: 200 };
  const encode = (value: number): string => {
    let [rest, text] = [value < 0 ? ~(value << 1) : value << 1, ""];
    while (rest >= 32) { text += String.fromCharCode((32 | (rest & 31)) + 63); rest >>= 5; }
    return text + String.fromCharCode(rest + 63);
  };
  const shape = [12_370_000, -1_520_000, 10_000, 10_000].map(encode).join("");
  const server = createServer(async (request, response) => {
    let body = "";
    for await (const part of request) body += part;
    asked.push(JSON.parse(body));
    response.statusCode = answer.status;
    response.end(JSON.stringify({ trip: {
      language: "fr-FR", summary: { length: 4.2, time: 540 },
      legs: [{ shape, maneuvers: [
        { instruction: "Conduisez vers le nord.", length: 4.2 }, { instruction: "Vous êtes arrivé.", length: 0 }] }],
    } }));
  });
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  return { url: `http://127.0.0.1:${(server.address() as AddressInfo).port}`, asked, server, answer };
}
