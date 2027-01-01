/**
 * Ranking of place-search results. The local server and the static page both use it.
 *
 * @typedef {{ name: string, kind: "street" | "place" | "address", category: string, district: string,
 *   lon: number, lat: number, osm: string }} Item
 * @typedef {Item & { other_names: string, weight: number }} Candidate
 */

/** Words that do not help to find a place. */
const SMALL_WORDS = new Set("a au aux d de des du en et l la le les of the".split(" "));
const RESULTS = 8;
/** One place is often mapped twice, and a street in several pieces. One result is enough. */
const SAME_M = { place: 500, address: 500, street: 2000 };

/** @param {string} text @returns {string[]} */
export function plainWords(text) {
  return text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
}

/** @param {string} text @returns {string[]} */
export function usefulWords(text) {
  const words = plainWords(text);
  const kept = words.filter((word) => !SMALL_WORDS.has(word));
  return (kept.length > 0 ? kept : words).slice(0, 8);
}

/** @param {readonly [number, number]} a @param {readonly [number, number]} b @returns {number} */
export function distanceM(a, b) {
  const rad = Math.PI / 180;
  const x = (b[0] - a[0]) * rad * Math.cos(((a[1] + b[1]) / 2) * rad);
  return 6_371_000 * Math.hypot(x, (b[1] - a[1]) * rad);
}

/** @param {Candidate} item @param {string[]} asked */
function score(item, asked) {
  const name = usefulWords(item.name);
  const whole = asked.filter((word) => name.includes(word)).length / asked.length;
  const exact = name.join(" ") === asked.join(" ") ? 1 : 0;
  const extra = Math.max(0, name.length - asked.length);
  return 10 * whole + 3 * exact + item.weight - 0.5 * extra;
}

/** Best results first, without repeats. @param {Candidate[]} candidates @param {string[]} asked @returns {Item[]} */
export function rank(candidates, asked) {
  const ranked = candidates
    .map((item) => ({ item, score: score(item, asked) }))
    .sort((a, b) => b.score - a.score || (a.item.osm < b.item.osm ? -1 : 1));
  /** @type {Item[]} */
  const results = [];
  for (const { item } of ranked) {
    const name = plainWords(item.name).join(" ");
    const known = results.some(
      (other) =>
        other.kind === item.kind &&
        plainWords(other.name).join(" ") === name &&
        distanceM([other.lon, other.lat], [item.lon, item.lat]) < SAME_M[item.kind],
    );
    if (known) continue;
    const { other_names: _names, weight: _weight, ...shown } = item;
    results.push(shown);
    if (results.length === RESULTS) break;
  }
  return results;
}

/**
 * The search of the static page: every word must begin a word of the name, another name or
 * the district. @param {Candidate[]} items @param {string} text @returns {Item[]}
 */
export function searchItems(items, text) {
  const asked = usefulWords(text);
  if (asked.length === 0) return [];
  const found = items.filter((item) => {
    const words = plainWords(`${item.name} ${item.other_names} ${item.district}`);
    return asked.every((word) => words.some((candidate) => candidate.startsWith(word)));
  });
  return rank(found, asked);
}
