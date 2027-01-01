/** Data of the static page: everything is in files next to it and the browser does the search. */
import { searchItems } from "./search.js";

const get = async (path) => (await fetch(path)).json();
const [facts, items, routes] = await Promise.all([get("pack.json"), get("places.json"), get("samples.json")]);

export const pack = facts;
export const samples = routes;
export const search = async (text) => searchItems(items, text);
export const findRoute = async (_start, end) => samples.find((sample) => sample.end.osm === end.osm)?.route ?? null;
