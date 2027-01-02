import { previewStyle, SOURCES } from "./layers.js";
import { addressOf, overlay } from "./overlay.js";
import * as maplibregl from "./vendor/maplibre-gl.mjs";

const element = (id) => document.getElementById(id);
const make = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
const load = async (path) => {
  const answer = await fetch(path);
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return answer.json();
};
const [preview, pack] = await Promise.all([load("data/preview.json"), load("pack.json")]);

const map = new maplibregl.Map({
  container: "map", style: previewStyle(pack), center: preview.districts[0].center, zoom: 15.5, minZoom: 11, maxZoom: 20,
  attributionControl: false, dragRotate: false, pitchWithRotate: false,
});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.AttributionControl({ compact: false }));
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.ScaleControl(), "bottom-left");

let current = null; // the district on the screen, with its two files
const ready = new Promise((resolve) => map.on("load", resolve));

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
  for (const [name, id] of Object.entries(SOURCES)) map.getSource(id).setData(drawn[name]);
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
