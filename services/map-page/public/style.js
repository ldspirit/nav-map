/** Map style for the OpenMapTiles schema. Colours are pale so that the route stands out. */

const NAME = ["coalesce", ["get", "name:fr"], ["get", "name"]];
const wide = (...stops) => ["interpolate", ["exponential", 1.5], ["zoom"], ...stops];
const isClass = (...names) => ["match", ["get", "class"], names, true, false];
const layer = (id, type, source_layer, more) => ({ id, type, source: "base", "source-layer": source_layer, ...more });

/** Road classes from small to large: colour, edge colour, zoom where they start, widths at zoom 10, 14 and 18. */
const ROADS = [
  ["path", ["path", "track"], "#d9cdbb", null, 14, [0.3, 1, 4]],
  ["small", ["minor", "service"], "#ffffff", "#d8d3c8", 12, [0.3, 2, 16]],
  ["tertiary", ["tertiary"], "#ffffff", "#cbc5b8", 10, [0.6, 4, 20]],
  ["secondary", ["secondary"], "#fdf0c4", "#d9c48a", 9, [0.9, 5, 24]],
  ["primary", ["primary"], "#fbdf9d", "#d3ac5c", 7, [1.3, 6, 28]],
  ["trunk", ["trunk", "motorway"], "#f9c987", "#cf9a4f", 6, [1.7, 7, 30]],
];

function roads() {
  const line = (id, classes, minzoom, color, width) =>
    layer(id, "line", "transportation", {
      minzoom,
      filter: ["all", ["==", ["geometry-type"], "LineString"], isClass(...classes)],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": color, "line-width": width },
    });
  const width = ([a, b, c], extra) => wide(10, a + extra, 14, b + extra, 18, c + extra);
  return [
    ...ROADS.filter(([, , , edge]) => edge).map(([id, classes, , edge, zoom, w]) =>
      line(`road-${id}-edge`, classes, Math.max(zoom, 11), edge, width(w, 1.4)),
    ),
    ...ROADS.map(([id, classes, color, , zoom, w]) => line(`road-${id}`, classes, zoom, color, width(w, 0))),
  ];
}

const label = (id, source_layer, minzoom, filter, size, color, more = {}) =>
  layer(id, "symbol", source_layer, {
    minzoom,
    filter,
    layout: { "text-field": NAME, "text-font": ["sans-serif"], "text-size": size, "text-max-width": 8, ...more },
    paint: { "text-color": color, "text-halo-color": "#ffffff", "text-halo-width": 1.5 },
  });

export function mapStyle(pack) {
  return {
    version: 8,
    sources: {
      base: {
        type: "vector",
        tiles: [new URL(".", document.baseURI).href + pack.tiles],
        minzoom: 6,
        maxzoom: 14,
        bounds: pack.bounds,
        attribution: pack.licences
          .map(({ attribution, url }) => `<a href="${url}" target="_blank" rel="noreferrer">${attribution}</a>`)
          .join(" "),
      },
    },
    layers: [
      { id: "land", type: "background", paint: { "background-color": "#f6f3ec" } },
      layer("green", "fill", "landcover", {
        filter: isClass("grass", "wood", "wetland"),
        paint: { "fill-color": "#dfead2", "fill-opacity": 0.8 },
      }),
      layer("park", "fill", "park", { paint: { "fill-color": "#d3e6c4", "fill-opacity": 0.7 } }),
      layer("landuse", "fill", "landuse", {
        filter: isClass("school", "university", "hospital", "stadium", "commercial", "industrial", "military"),
        paint: {
          "fill-color": ["match", ["get", "class"], ["hospital"], "#f7dfdd", ["stadium"], "#d3e6c4", "#ebe6da"],
        },
      }),
      layer("airport", "fill", "aeroway", {
        filter: ["==", ["geometry-type"], "Polygon"],
        paint: { "fill-color": "#e6e3ea" },
      }),
      layer("water", "fill", "water", { paint: { "fill-color": "#aed3e8" } }),
      layer("stream", "line", "waterway", {
        paint: { "line-color": "#aed3e8", "line-width": wide(9, 0.6, 16, 5) },
      }),
      layer("building", "fill", "building", {
        minzoom: 14,
        paint: { "fill-color": "#e3dccf", "fill-outline-color": "#cfc6b5" },
      }),
      ...roads(),
      layer("runway", "line", "aeroway", {
        filter: ["==", ["geometry-type"], "LineString"],
        paint: { "line-color": "#c9c4d1", "line-width": wide(10, 1, 15, 16) },
      }),
      layer("rail", "line", "transportation", {
        filter: isClass("rail"),
        paint: { "line-color": "#8d8d93", "line-width": 1.4, "line-dasharray": [4, 2] },
      }),
      layer("border", "line", "boundary", {
        filter: ["<=", ["get", "admin_level"], 4],
        paint: { "line-color": "#a890b0", "line-width": 1, "line-dasharray": [3, 2] },
      }),
      // Labels. The last layer gets its place first, so streets come after places: in the
      // centre, place names would otherwise leave no room for a single street name.
      label("poi-name", "poi", 14, ["<=", ["get", "rank"], ["step", ["zoom"], 8, 15, 20, 16, 200]], 12, "#6a4a2c"),
      label("street-name", "transportation_name", 13, ["has", "name"], 12, "#4b4a45", {
        "symbol-placement": "line",
        "symbol-spacing": 150,
      }),
      label("airport-name", "aerodrome_label", 10, ["has", "name"], 13, "#5a4a78"),
      label("district-name", "place", 11, isClass("suburb", "quarter", "neighbourhood", "hamlet", "isolated_dwelling"),
        wide(11, 11, 15, 15), "#54616b"),
      label("town-name", "place", 7, isClass("city", "town", "village"),
        ["match", ["get", "class"], "city", 20, "town", 15, 12], "#1d2b36"),
    ],
  };
}
