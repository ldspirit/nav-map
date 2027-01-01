/** The preview's map: the public map style, with the platform's buildings, names and numbers. */
import { mapStyle } from "./style.js";

export const OWN = "#6b2fa0";
export const SOURCES = { buildings: "own-buildings", streets: "own-streets", numbers: "own-numbers" };
export const nothing = { type: "FeatureCollection", features: [] };

const text = (field, size, more = {}) => ({ "text-font": ["sans-serif"], "text-field": ["get", field], "text-size": size, ...more });

export function previewStyle(pack) {
  const style = mapStyle(pack);
  // Buildings come from Open Buildings here. OpenStreetMap's would be drawn twice.
  const layers = style.layers.filter(({ id }) => id !== "building");
  const put = (before, ...added) => layers.splice(layers.findIndex(({ id }) => id === before), 0, ...added);
  put("road-path", // below the roads, where the map's own buildings would be
    { id: "building-fill", type: "fill", source: SOURCES.buildings, minzoom: 14, paint: {
      "fill-color": ["match", ["get", "state"], "reserved", "#cdb4e6", "review", "#f2b36b", "#c9ced2"],
      "fill-outline-color": "#8d7aa3" } },
    { id: "building-chosen", type: "fill", source: SOURCES.buildings, filter: ["==", ["get", "index"], -1],
      paint: { "fill-color": OWN } });
  // The last label layer gets its place first. House numbers come after every street name, or
  // they would leave no room for one; and a generated name comes before one of OpenStreetMap.
  put("street-name",
    { id: "own-number", type: "symbol", source: SOURCES.numbers, minzoom: 16.5, layout: text("number", 12),
      paint: { "text-color": "#1d2b36", "text-halo-color": "#ffffff", "text-halo-width": 1.5 } });
  put("airport-name",
    { id: "own-street-name", type: "symbol", source: SOURCES.streets, minzoom: 14, filter: ["==", ["get", "generated"], true],
      layout: text("name", 12, { "symbol-placement": "line", "symbol-spacing": 150 }),
      paint: { "text-color": OWN, "text-halo-color": "#ffffff", "text-halo-width": 1.8 } });
  const own = Object.values(SOURCES).map((id) => [id, { type: "geojson", data: nothing }]);
  return { ...style, layers, sources: { ...style.sources, ...Object.fromEntries(own) } };
}
