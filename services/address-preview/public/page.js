import { addressOf, overlay } from "./overlay.js";
import { mapStyle } from "./style.js";
import * as maplibregl from "./vendor/maplibre-gl.mjs";

const element = (id) => document.getElementById(id);
const make = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
const load = async (path) => {
  const answer = await fetch(path);
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return answer.json();
};
const OWN = "#6b2fa0";
const [preview, pack] = await Promise.all([load("data/preview.json"), load("pack.json")]);

const style = mapStyle(pack);
// Buildings come from Open Buildings here. OpenStreetMap's would be drawn twice.
style.layers = style.layers.filter(({ id }) => id !== "building");
const map = new maplibregl.Map({
  container: "map", style, center: preview.districts[0].center, zoom: 15.5, minZoom: 11, maxZoom: 20,
  attributionControl: false, dragRotate: false, pitchWithRotate: false,
});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.AttributionControl({ compact: false }));
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.ScaleControl(), "bottom-left");

const nothing = { type: "FeatureCollection", features: [] };
const source = { buildings: "own-buildings", streets: "own-streets", numbers: "own-numbers" };
let current = null; // the district on the screen, with its two files

const ready = new Promise((resolve) => map.on("load", () => {
  for (const id of Object.values(source)) map.addSource(id, { type: "geojson", data: nothing });
  const under = "road-path"; // below the roads, where the map's own buildings would be
  map.addLayer({ id: "building-fill", type: "fill", source: source.buildings, minzoom: 14, paint: {
    "fill-color": ["match", ["get", "state"], "reserved", "#cdb4e6", "review", "#f2b36b", "#c9ced2"],
    "fill-outline-color": "#8d7aa3",
  } }, under);
  map.addLayer({ id: "building-chosen", type: "fill", source: source.buildings, filter: ["==", ["get", "index"], -1],
    paint: { "fill-color": OWN } }, under);
  const text = { "text-font": ["sans-serif"] };
  map.addLayer({ id: "own-street-name", type: "symbol", source: source.streets, minzoom: 14,
    filter: ["==", ["get", "generated"], true],
    layout: { ...text, "text-field": ["get", "name"], "text-size": 13, "symbol-placement": "line", "symbol-spacing": 220 },
    paint: { "text-color": OWN, "text-halo-color": "#ffffff", "text-halo-width": 1.8 } }, "poi-name");
  map.addLayer({ id: "own-number", type: "symbol", source: source.numbers, minzoom: 16.5,
    layout: { ...text, "text-field": ["get", "number"], "text-size": 12 },
    paint: { "text-color": "#1d2b36", "text-halo-color": "#ffffff", "text-halo-width": 1.5 } }, "poi-name");
  resolve();
}));

function show(index) {
  const { own, roads, key } = current;
  const property = own.properties[index];
  if (!property) return hide();
  const generated = property.street !== null && own.streets[property.street].name !== null;
  element("address").textContent = addressOf(own, roads, index) ?? "Sans numéro";
  element("facts").replaceChildren(...[
    property.state === "reserved" ? "Numéro réservé : visible seulement dans cet aperçu."
      : property.state === "review" ? "Regroupement trop incertain : à vérifier."
      : "Aucune rue proche, ou rue qui a déjà des numéros.",
    ...(property.street === null ? []
      : [generated ? "Nom de rue produit automatiquement." : "Nom de rue d’OpenStreetMap."]),
    `Bâtiments : ${property.buildings.length}. Confiance du regroupement : ${Math.round(property.confidence * 100)} %.`,
  ].map((text) => make("li", text)));
  element("place").hidden = false;
  map.setFilter("building-chosen", ["==", ["get", "index"], index]);
  history.replaceState(null, "", `#${key}/${index}`);
}

function hide() {
  element("place").hidden = true;
  map.setFilter("building-chosen", ["==", ["get", "index"], -1]);
  if (current) history.replaceState(null, "", `#${current.key}`);
}

async function open(key, index) {
  const district = preview.districts.find((one) => one.key === key) ?? preview.districts[0];
  delete document.body.dataset.district;
  const [own, roads] = await Promise.all([load(`data/own-${district.key}.json`), load(`data/osm-${district.key}.json`)]);
  await ready;
  current = { key: district.key, own, roads };
  const drawn = overlay(own, roads);
  for (const [name, id] of Object.entries(source)) map.getSource(id).setData(drawn[name]);
  for (const button of element("districts").children) {
    button.setAttribute("aria-pressed", String(button.dataset.key === district.key));
  }
  // The position mark of a district is a recorded sentence and is shown word for word.
  element("position").replaceChildren(
    `${district.streets} rues, ${district.numbers} numéros. Position : `, Object.assign(make("q", district.position), { lang: "en" }));
  hide();
  const at = own.properties[index]?.at;
  map.jumpTo({ center: at ?? district.center, zoom: at ? 18 : 15.5 });
  if (at) show(index);
  document.body.dataset.district = district.key;
}

const fail = (error) => {
  element("notice").textContent = "L’aperçu ne peut pas être affiché.";
  element("notice").hidden = false;
  console.error(error);
};
const fromAddress = () => {
  const [key, index] = location.hash.slice(1).split("/");
  return open(key, /^\d+$/.test(index ?? "") ? Number(index) : undefined).catch(fail);
};

element("districts").replaceChildren(...preview.districts.map(({ key, name }) => {
  const button = Object.assign(make("button", name), { type: "button", onclick: () => open(key).catch(fail) });
  button.dataset.key = key;
  return button;
}));
element("sources").replaceChildren(...[...preview.licences, ...pack.licences].flatMap(({ attribution, url }) => [
  Object.assign(make("a", attribution), { href: url, target: "_blank", rel: "noreferrer" }), " "]));
element("close").onclick = hide;
map.on("click", "building-fill", (event) => show(event.features[0].properties.index));
addEventListener("hashchange", fromAddress);
globalThis.previewmap = map; // for the browser test
await fromAddress();
