/** Reads one offline pack. The launcher has already checked it against its manifest. */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { type Candidate, type Item, rank, usefulWords } from "../public/search.js";

export type Point = [lon: number, lat: number];

export interface Manifest {
  title: string;
  version: string;
  data_timestamp: string;
  instruction_language: string;
  bounds: [west: number, south: number, east: number, north: number];
  center: Point;
  /** Searches whose first result gets a route on the static page. */
  samples: string[];
  licences: { attribution: string; url: string }[];
}

export type { Item };

const [MIN_ZOOM, MAX_ZOOM] = [6, 14];
const COLUMNS = "i.name, i.kind, i.category, i.district, i.lon, i.lat, i.osm, i.other_names, i.weight";

export class Pack {
  readonly manifest: Manifest;
  readonly #tiles: DatabaseSync;
  readonly #search: DatabaseSync;

  constructor(folder: string) {
    this.manifest = JSON.parse(readFileSync(join(folder, "manifest.json"), "utf8")) as Manifest;
    this.#tiles = new DatabaseSync(join(folder, "map.mbtiles"), { readOnly: true });
    this.#search = new DatabaseSync(join(folder, "search.sqlite"), { readOnly: true });
  }

  /** A gzip-compressed vector tile. */
  tile(zoom: number, column: number, row: number): Uint8Array | undefined {
    const found = this.#tiles
      .prepare("select tile_data from tiles where zoom_level = ? and tile_column = ? and tile_row = ?")
      .get(zoom, column, 2 ** zoom - 1 - row);
    return found?.["tile_data"] as Uint8Array | undefined;
  }

  /** Every tile position that touches the pack's bounds, whether or not a tile exists. */
  *tilesInBounds(): Generator<{ zoom: number; column: number; row: number }> {
    const [west, south, east, north] = this.manifest.bounds;
    for (let zoom = MIN_ZOOM; zoom <= MAX_ZOOM; zoom++) {
      const size = 2 ** zoom;
      const column = (lon: number) => Math.floor(((lon + 180) / 360) * size);
      const row = (lat: number) =>
        Math.floor(((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2) * size);
      for (let x = column(west); x <= column(east); x++) {
        for (let y = row(north); y <= row(south); y++) yield { zoom, column: x, row: y };
      }
    }
  }

  /** Every word must match the start of a word in the name, another name or the district. */
  search(text: string): Item[] {
    const asked = usefulWords(text);
    if (asked.length === 0) return [];
    const candidates = this.#search
      .prepare(
        `select ${COLUMNS} from item_text t join item i on i.id = t.rowid
          where item_text match ? order by bm25(item_text, 10, 5, 1) - i.weight limit 200`,
      )
      .all(asked.map((word) => `"${word}"*`).join(" ")) as unknown as Candidate[];
    return rank(candidates, asked);
  }

  /** Everything that can be found, for the static page. */
  items(): Candidate[] {
    return this.#search.prepare(`select ${COLUMNS} from item i order by i.id`).all() as unknown as Candidate[];
  }

  contains([lon, lat]: Point): boolean {
    const [west, south, east, north] = this.manifest.bounds;
    return lon >= west && lon <= east && lat >= south && lat <= north;
  }

  close(): void {
    this.#tiles.close();
    this.#search.close();
  }
}
