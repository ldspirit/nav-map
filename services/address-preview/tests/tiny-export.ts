/** A very small invented export: no street or number of a real district. */
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const MARK = "from OpenStreetMap, to be confirmed by Luc";
const square = (lon: number, lat: number) =>
  [[[[lon, lat], [lon + 1e-4, lat], [lon + 1e-4, lat + 1e-4], [lon, lat + 1e-4], [lon, lat]]]];
const property = (lon: number, lat: number, more: object) => ({
  at: [lon, lat], number: null, side: null, street: null, confidence: 0.11, state: "reserved", buildings: [square(lon, lat)], ...more,
});

export function files(): Record<string, any> {
  const district = (key: string, name: string, position: string) =>
    ({ key, name, position, bounds: [-1.5, 12.3, -1.4, 12.4], center: [-1.45, 12.35], streets: 2, properties: 4, numbers: 2 });
  const own = (key: string, name: string) => ({
    label: "DONNÉES DE TEST", district: key, licence: "Proprietary",
    streets: [{ name, ways: [11, 12] }, { name: null, ways: [13] }],
    properties: [
      property(-1.45, 12.35, { number: "1", side: "left", street: 0, buildings: [square(-1.45, 12.35), square(-1.449, 12.35)] }),
      property(-1.46, 12.35, { number: "12A", side: "right", street: 1, confidence: 0.48 }),
      property(-1.47, 12.35, { state: "review", confidence: 0.02 }),
      property(-1.48, 12.35, { state: "no_number" }),
    ],
  });
  const roads = {
    licence: "ODbL 1.0",
    ways: {
      11: { name: null, line: [[-1.45, 12.34], [-1.45, 12.35]] },
      12: { name: null, line: [[-1.45, 12.36], [-1.45, 12.35]] },
      13: { name: "Avenue <b>Inventée</b>", line: [[-1.46, 12.34], [-1.46, 12.36]] },
    },
  };
  return {
    "preview.json": {
      label: "DONNÉES DE TEST", country: "BF", created_at: "2027-01-01T00:00:00+00:00", compound_confidence: 0.05,
      districts: [district("first", "Premier", "a box round invented names"), district("second-2", "Deuxième", MARK)],
      licences: [{ attribution: "Bâtiments : Google Open Buildings v3, CC BY 4.0", url: "https://example.test/" }],
    },
    "own-first.json": own("first", "Rue du Modèle"), "osm-first.json": roads,
    "own-second-2.json": own("second-2", "Impasse du Modèle"), "osm-second-2.json": roads,
  };
}

export function tinyExport(change: (all: Record<string, any>) => void = () => {}): string {
  const folder = mkdtempSync(join(tmpdir(), "preview-"));
  const all = files();
  change(all);
  for (const [name, data] of Object.entries(all)) writeFileSync(join(folder, name), JSON.stringify(data));
  return folder;
}
