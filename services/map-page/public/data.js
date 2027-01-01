/** Where the page gets its data: the local server. The static page replaces this file by data-static.js. */

const get = async (path) => (await fetch(path)).json();

export const pack = await get("pack.json");
/** Routes that were calculated in advance; null when routes are calculated on request. */
export const samples = null;
export const search = async (text) => (await get(`search?q=${encodeURIComponent(text)}`)).results;

/** The route, null when there is none, or an error when the service does not answer. */
export async function findRoute(start, end, mode) {
  const response = await fetch(`route?from=${start.at.join()}&to=${end.at.join()}&mode=${mode}`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`route: ${response.status}`);
  return response.json();
}
