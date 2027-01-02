/**
 * M4 T11 without a browser: the real export has room for generated names and for numbers on a
 * phone and on a wide screen. The first check in a browser found a page that showed no name,
 * because the house numbers got their place first. Prints only counts.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";
import { Pack } from "../../map-page/src/pack.ts";
import { previewStyle, SOURCES } from "../public/layers.js";
import { overlay } from "../public/overlay.js";
import { placedLabels } from "./placement.ts";
import { quietly } from "./quiet.ts";

const folder = join(process.env["NAVMAP_TEST_OUT"]!, "preview");
const read = quietly((name: string) => JSON.parse(readFileSync(join(folder, name), "utf8")));
const pack = new Pack(process.env["NAVMAP_TEST_PACK"]!);
const style = previewStyle({ ...pack.manifest, tiles: "tiles/{z}/{x}/{y}" });

test.for((await read("preview.json")).districts as { key: string; center: [number, number] }[])(
  "T11 names and numbers find a place: $key", quietly(async ({ key, center }) => {
    const { streets, numbers } = overlay(await read(`own-${key}.json`), await read(`osm-${key}.json`));
    const data = { [SOURCES.streets]: streets, [SOURCES.numbers]: numbers };
    for (const size of [[390, 480], [1280, 560]] as [number, number][]) {
      const shown = async (zoom: number) => {
        const labels = await placedLabels(style, pack, data, { center, zoom, size });
        return { names: new Set(labels["own-street-name"]).size, numbers: new Set(labels["own-number"]).size };
      };
      const [opened, closer] = [await shown(15.5), await shown(17.5)];
      console.log(`RECORD ${key}, room at ${size.join(" x ")}: ${JSON.stringify({ opened, closer })}`);
      expect(opened.names).toBeGreaterThanOrEqual(2);
      expect(closer.names).toBeGreaterThanOrEqual(1);
      expect(closer.numbers).toBeGreaterThanOrEqual(10);
    }
  }));
