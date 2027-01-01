/**
 * Which labels the map library would draw, without a browser.
 *
 * It runs the library's own code for laying out and placing labels, from its published
 * sources, on the real tiles and the real export. Only the width of letters is assumed
 * (Arial's). It does not draw anything, so it cannot replace the test in a browser, but it
 * finds a label layer that leaves no room for another one before anything is published.
 */
import { gunzipSync } from "node:zlib";
import type { Pack } from "../../map-page/src/pack.ts";

const part = async (path: Promise<any>) => path;
const { VectorTile } = await part(import("@mapbox/vector-tile" as string));
const { PbfReader } = await part(import("pbf" as string));
const { GeoJSONVT } = await part(import("@maplibre/geojson-vt" as string));
const { GeoJSONWrapper } = await part(import("@maplibre/vt-pbf" as string));
const { WorkerTile } = await part(import("library/source/worker_tile.ts" as string));
const { StyleLayerIndex } = await part(import("library/style/style_layer_index.ts" as string));
const { createStyleLayer } = await part(import("library/style/create_style_layer.ts" as string));
const { EvaluationParameters } = await part(import("library/style/evaluation_parameters.ts" as string));
const { OverscaledTileID } = await part(import("library/tile/tile_id.ts" as string));
const { Tile } = await part(import("library/tile/tile.ts" as string));
const { SymbolBucket } = await part(import("library/data/bucket/symbol_bucket.ts" as string));
const { CrossTileSymbolIndex } = await part(import("library/symbol/cross_tile_symbol_index.ts" as string));
const { PauseablePlacement } = await part(import("library/style/pauseable_placement.ts" as string));
const { AlphaImage } = await part(import("library/util/image.ts" as string));
const { SubdivisionGranularitySetting } = await part(import("library/render/subdivision_granularity_settings.ts" as string));
const { createTestCamera } = await part(import("library/util/test/util.ts" as string));
const Point = (await part(import("@mapbox/point-geometry" as string))).default;

const EXTENT = 8192;
/** Widths of Arial's letters in thousandths of the text size. Most small letters have 556. */
const WIDTHS: Record<string, number> = {
  " ": 278, "'": 191, "’": 222, "-": 333, ".": 278, "(": 333, ")": 333, "/": 278, ",": 278, "&": 667,
  C: 722, D: 722, F: 611, G: 778, H: 722, I: 278, J: 500, L: 556, M: 833, N: 722, O: 778, Q: 778, R: 722, T: 611, U: 722,
  W: 944, Z: 611, c: 500, f: 278, i: 222, j: 222, k: 500, l: 222, m: 833, r: 333, s: 500, t: 278, v: 500, w: 722, x: 500, y: 500, z: 500,
};
const width = (letter: string): number => {
  const plain = letter.normalize("NFD")[0]!;
  return WIDTHS[letter] ?? WIDTHS[plain] ?? (/[A-Z]/.test(plain) ? 667 : 556);
};
/** Answers the library's request for letters, as the browser's own fonts would. */
const letters = { sendAsync: async ({ data }: any) =>
  Object.fromEntries(Object.entries(data.stacks).map(([stack, variants]: any) => [stack,
    Object.fromEntries(Object.entries(variants).map(([variant, ids]: any) => [variant,
      Object.fromEntries(ids.map((id: string) => {
        const advance = (width(id) * 24) / 1000, whole = Math.ceil(advance);
        return [id, { id: id.codePointAt(0), bitmap: new AlphaImage({ width: (whole + 6) * 2, height: 48 }),
          metrics: { width: whole, height: 18, left: 0, top: -8, advance, isDoubleResolution: true } }];
      }))]))])) };

export interface View { center: [number, number]; zoom: number; size: [width: number, height: number] }

/** The labels inside the view, by layer: the value that each layer shows. */
export async function placedLabels(style: any, pack: Pack, data: Record<string, any>, view: View): Promise<Record<string, string[]>> {
  const { center, zoom, size } = view;
  const whole = Math.floor(zoom);
  const specs = style.layers.filter((one: any) => one.type === "symbol");
  const layers: Record<string, any> = {};
  for (const spec of specs) {
    layers[spec.id] = createStyleLayer(spec, {});
    layers[spec.id].recalculate(new EvaluationParameters(zoom), []);
  }
  const tiles: Record<string, any[]> = {};
  const index = new CrossTileSymbolIndex();
  const sine = Math.sin((center[1] * Math.PI) / 180);
  for (const source of new Set<string>(specs.map((spec: any) => spec.source))) {
    const own = specs.filter((spec: any) => spec.source === source);
    const most = Math.min(whole, style.sources[source].maxzoom ?? 18);
    const count = 2 ** most, pixels = 512 * 2 ** (zoom - most);
    const x = (center[0] / 360 + 0.5) * count, y = (0.5 - Math.log((1 + sine) / (1 - sine)) / (4 * Math.PI)) * count;
    const cut = data[source] && new GeoJSONVT(data[source],
      { buffer: 128 * 16, tolerance: 0.375 * 16, extent: EXTENT, maxZoom: 18, generateId: false });
    const read = (column: number, row: number): any => {
      if (cut) {
        const found = cut.getTile(most, column, row);
        return found && new GeoJSONWrapper(found.features, { version: 2, extent: EXTENT });
      }
      const found = pack.tile(most, column, row);
      return found && new VectorTile(new PbfReader(gunzipSync(found)));
    };
    tiles[source] = [];
    for (let column = Math.floor(x - size[0] / 2 / pixels); column <= Math.floor(x + size[0] / 2 / pixels); column++) {
      for (let row = Math.floor(y - size[1] / 2 / pixels); row <= Math.floor(y + size[1] / 2 / pixels); row++) {
        const content = read(column, row);
        if (!content) continue;
        const id = new OverscaledTileID(whole, 0, most, column, row);
        const tileSize = 512 * id.overscaleFactor();
        const laid = await new WorkerTile({ tileID: id, uid: `${source}/${column}/${row}`, zoom: whole, pixelRatio: 2, tileSize, source })
          .parse(content, new StyleLayerIndex(own), [], letters, SubdivisionGranularitySetting.noSubdivision);
        const tile = Object.assign(new Tile(id, tileSize),
          { state: "loaded", latestFeatureIndex: laid.featureIndex, collisionBoxArray: laid.collisionBoxArray, buckets: {}, content: read(column, row) });
        for (const bucket of laid.buckets) {
          bucket.layers = bucket.layerIds.map((one: string) => layers[one]);
          for (const one of bucket.layerIds) tile.buckets[one] = bucket;
        }
        tiles[source]!.push(tile);
      }
    }
    for (const spec of own) index.addLayer(layers[spec.id], tiles[source], center[0]);
  }
  const camera = createTestCamera({ width: size[0], height: size[1], zoom, center, minZoom: 9, maxZoom: 20 }).projectedCamera;
  const order = specs.map((spec: any) => spec.id);
  const placing = new PauseablePlacement(camera, undefined, order, true, false, 0, true);
  placing.continuePlacement(order, layers, tiles);
  const corners = [[0, 0], [size[0], 0], size, [0, size[1]], [0, 0]].map(([a, b]) => new Point(a, b));
  const placed = placing.commit(0).collisionIndex.queryRenderedSymbols(corners);
  const labels: Record<string, string[]> = {};
  for (const spec of specs) {
    const field = spec.source === "base" ? "name" : spec.layout["text-field"][1];
    labels[spec.id] = tiles[spec.source]!.flatMap((tile) => {
      const bucket = tile.buckets[spec.id];
      if (!(bucket instanceof SymbolBucket)) return [];
      const content = tile.content.layers[spec["source-layer"] ?? "_geojsonTileLayer"];
      return [...new Set<number>(placed[(bucket as any).bucketInstanceId] ?? [])].map((i) => String(content.feature(i).properties[field]));
    });
  }
  return labels;
}
