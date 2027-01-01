import { findRoute, pack, samples, search as searchPlaces } from "./data.js";
import { mapStyle } from "./style.js";
import * as maplibregl from "./vendor/maplibre-gl.mjs";

const element = (id) => document.getElementById(id);

/** French names of the most common kinds of place. Others show their district only. */
const KINDS = {
  "amenity=hospital": "Hôpital", "amenity=clinic": "Clinique", "amenity=pharmacy": "Pharmacie",
  "amenity=university": "Université", "amenity=college": "Établissement supérieur", "amenity=school": "École",
  "amenity=marketplace": "Marché", "amenity=place_of_worship": "Lieu de culte", "amenity=bank": "Banque",
  "amenity=bus_station": "Gare routière", "amenity=fuel": "Station-service", "amenity=police": "Police",
  "amenity=restaurant": "Restaurant", "amenity=bar": "Bar", "amenity=townhall": "Mairie",
  "amenity=embassy": "Ambassade", "office=diplomatic": "Ambassade", "office=government": "Administration",
  "tourism=hotel": "Hôtel", "tourism=guest_house": "Maison d’hôtes", "tourism=museum": "Musée",
  "historic=monument": "Monument", "historic=memorial": "Mémorial", "leisure=stadium": "Stade",
  "leisure=park": "Parc", "aeroway=aerodrome": "Aéroport", "railway=station": "Gare",
  "highway=bus_stop": "Arrêt de bus", "place=suburb": "Quartier", "place=quarter": "Quartier",
  "place=neighbourhood": "Quartier", "place=village": "Village", "place=town": "Ville", "place=city": "Ville",
};
/** Speeds come from OpenStreetMap and the routing engine. Nobody has compared them with real trips. */
const WARNING = "Durée sans trafic, non vérifiée sur place.";
const SETTINGS = { start: { at: pack.center, name: "Centre-ville" }, mode: "car" };
const trip = { ...SETTINGS, end: null, choosingStart: false };
/** Counts requests, so that a slow old answer never replaces a newer one. */
let searchNumber = 0;
let routeNumber = 0;

const [west, south, east, north] = pack.bounds;
const map = new maplibregl.Map({
  container: "map",
  style: mapStyle(pack),
  center: pack.center,
  zoom: 12,
  minZoom: 9,
  maxZoom: 18,
  maxBounds: [[west - 0.1, south - 0.1], [east + 0.1, north + 0.1]],
  attributionControl: false,
  dragRotate: false,
  pitchWithRotate: false,
});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.AttributionControl({ compact: false }));
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.ScaleControl(), "bottom-left");
const startMarker = new maplibregl.Marker({ color: "#2b7a3d" });
const endMarker = new maplibregl.Marker({ color: "#c0392b" });

const line = (coordinates) => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates } });
const nothing = { type: "FeatureCollection", features: [] };

map.on("load", () => {
  map.addSource("route", { type: "geojson", data: nothing });
  map.addSource("walk", { type: "geojson", data: nothing });
  const layout = { "line-cap": "round", "line-join": "round" };
  const under = "poi-name"; // the first label: all labels stay readable on top of the route
  map.addLayer({ id: "route-edge", type: "line", source: "route", layout,
    paint: { "line-color": "#ffffff", "line-width": 9 } }, under);
  map.addLayer({ id: "route", type: "line", source: "route", layout,
    paint: { "line-color": "#1559d6", "line-width": 5.5 } }, under);
  map.addLayer({ id: "walk", type: "line", source: "walk",
    paint: { "line-color": "#1559d6", "line-width": 3, "line-dasharray": [1, 1.5] } }, under);
  document.body.dataset.map = "ready";
});

const distance = (m) =>
  m < 1000 ? `${Math.round(m / 10) * 10} m`
    : `${(m / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} km`;
const duration = (s) => {
  const minutes = Math.max(1, Math.round(s / 60));
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}`;
};
const make = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
const notice = (text) => {
  element("notice").textContent = text;
  element("notice").hidden = !text;
};

function showResults(results, query) {
  const list = element("results");
  list.replaceChildren(...results.map((result) => {
    const button = make("button", result.name);
    button.type = "button";
    const kind = result.kind === "street" ? "Rue" : result.kind === "address" ? "Adresse" : KINDS[result.category];
    button.append(make("small", [kind, result.district].filter(Boolean).join(" · ") || pack.title));
    button.addEventListener("click", () => choose(result));
    const row = document.createElement("li");
    row.append(button);
    return row;
  }));
  if (query && results.length === 0) {
    const row = document.createElement("li");
    row.append(make("p", "Aucun lieu trouvé. Essayez un autre mot."));
    list.append(row);
  }
  list.hidden = !query;
}

async function search() {
  const number = ++searchNumber;
  const query = element("query").value.trim();
  if (query.length < 2) return showResults([], "");
  try {
    const results = await searchPlaces(query);
    if (number === searchNumber) showResults(results, query);
  } catch {
    notice("La recherche ne répond pas.");
  }
}

function choose(result) {
  searchNumber++;
  element("query").value = result.name;
  element("query").blur();
  element("results").hidden = true;
  trip.end = { at: [result.lon, result.lat], name: result.name, osm: result.osm };
  drawRoute();
}

function clearRoute() {
  map.getSource("route").setData(nothing);
  map.getSource("walk").setData(nothing);
  element("steps").replaceChildren();
}

async function drawRoute() {
  const number = ++routeNumber;
  const { start, end, mode } = trip;
  if (document.body.dataset.map !== "ready") await new Promise((done) => map.once("load", done));
  element("trip").hidden = false;
  element("start").textContent = start.name;
  element("end").textContent = end.name;
  startMarker.setLngLat(start.at).addTo(map);
  endMarker.setLngLat(end.at).addTo(map);
  for (const button of document.querySelectorAll("[data-mode]")) {
    button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  }
  element("summary").textContent = "Calcul de l’itinéraire…";
  delete document.body.dataset.route;
  clearRoute();
  let route;
  let problem = samples
    ? "Pas de trajet d’exemple vers ce lieu."
    : "Aucun itinéraire trouvé pour ce trajet.";
  try {
    route = await findRoute(start, end, mode);
  } catch {
    problem = "Le calcul d’itinéraire ne répond pas.";
  }
  if (number !== routeNumber) return;
  element("sample").hidden = !(samples && route);
  map.resize(); // the panel has just taken some of the map's height
  if (!route) {
    element("summary").textContent = problem;
    map.easeTo({ center: end.at, zoom: 14 });
    return;
  }
  map.getSource("route").setData(line(route.line));
  const walks = [[start.at, route.line[0], route.start_gap_m], [route.line.at(-1), end.at, route.end_gap_m]];
  map.getSource("walk").setData({
    type: "FeatureCollection",
    features: walks.filter(([, , gap]) => gap > 15).map(([from, to]) => line([from, to])),
  });
  element("summary").textContent = `${distance(route.distance_m)} · ${duration(route.duration_s)}`;
  element("summary").append(make("small", route.end_gap_m > 50
    ? `Puis ${distance(route.end_gap_m)} hors des routes connues. ${WARNING}`
    : WARNING));
  element("steps").replaceChildren(...route.steps.map((step) => {
    const row = make("li", step.text);
    if (step.distance_m > 0) row.append(" ", make("small", distance(step.distance_m)));
    return row;
  }));
  const box = new maplibregl.LngLatBounds(start.at, end.at);
  for (const point of route.line) box.extend(point);
  map.fitBounds(box, { padding: 45, maxZoom: 16, duration: 0 });
  document.body.dataset.route = "drawn";
}

let waiting;
element("query").addEventListener("input", () => {
  clearTimeout(waiting);
  waiting = setTimeout(search, 180);
});
element("query").addEventListener("keydown", (event) => {
  if (event.key === "Escape") element("results").hidden = true;
  if (event.key === "Enter") element("results").querySelector("button")?.click();
});
element("change-start").addEventListener("click", () => {
  trip.choosingStart = true;
  notice("Touchez la carte pour choisir le départ.");
});
element("close").addEventListener("click", () => {
  routeNumber++;
  Object.assign(trip, SETTINGS, { end: null, choosingStart: false });
  clearRoute();
  notice("");
  startMarker.remove();
  endMarker.remove();
  element("trip").hidden = true;
  element("query").value = "";
  map.resize();
});
for (const button of document.querySelectorAll("[data-mode]")) {
  button.addEventListener("click", () => {
    trip.mode = button.dataset.mode;
    drawRoute();
  });
}
map.on("click", ({ lngLat }) => {
  element("results").hidden = true;
  if (!trip.choosingStart) return;
  const at = [Number(lngLat.lng.toFixed(6)), Number(lngLat.lat.toFixed(6))];
  if (at[0] < west || at[0] > east || at[1] < south || at[1] > north) {
    return notice("Ce point est hors de la carte. Choisissez-en un autre.");
  }
  trip.choosingStart = false;
  trip.start = { at, name: "Point choisi sur la carte" };
  notice("");
  drawRoute();
});
if (samples) {
  // Nothing is calculated here, so nothing that suggests it is offered.
  const date = new Date(pack.calculated_at).toLocaleDateString("fr-FR", { dateStyle: "long" });
  element("sample").textContent = `Trajet d’exemple, calculé le ${date}. Ce n’est pas un itinéraire en direct.`;
  element("change-start").hidden = true;
  document.querySelector(".modes").hidden = true;
  element("demo").hidden = false;
  element("show-samples").addEventListener("click", () => {
    searchNumber++;
    showResults(samples.map((sample) => sample.end), "exemples");
  });
}
/** For the acceptance test, which checks what is really drawn. */
globalThis.navmap = map;
