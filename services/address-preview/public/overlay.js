/** Puts the platform's streets and OpenStreetMap's roads together for drawing. The files keep
 * them apart; the way numbers connect them (ADR 0008). */

const same = (a, b) => a[0] === b[0] && a[1] === b[1];

/** Joins roads that touch end to end, in the order given, so that a long name has room. */
export function joinLines(lines) {
  const joined = [];
  for (const line of lines) {
    const last = joined.at(-1);
    if (last) {
      const [start, end] = [last[0], last.at(-1)];
      if (same(end, line[0])) { last.push(...line.slice(1)); continue; }
      if (same(end, line.at(-1))) { last.push(...line.slice(0, -1).reverse()); continue; }
      if (same(start, line[0])) { last.reverse().push(...line.slice(1)); continue; }
      if (same(start, line.at(-1))) { last.reverse().push(...line.slice(0, -1).reverse()); continue; }
    }
    joined.push([...line]);
  }
  return joined;
}

/** The name people read: the generated one, or the one OpenStreetMap gives the road today. */
export function streetName(street, roads) {
  return street.name ?? street.ways.map((way) => roads.ways[way]?.name).find(Boolean) ?? "(nom inconnu)";
}

export function addressOf(own, roads, index) {
  const { number, street } = own.properties[index];
  return number === null ? null : `${number} ${streetName(own.streets[street], roads)}`;
}

const collection = (features) => ({ type: "FeatureCollection", features });
const feature = (type, coordinates, properties) => ({ type: "Feature", properties, geometry: { type, coordinates } });

export function overlay(own, roads) {
  return {
    streets: collection(own.streets.flatMap((street) =>
      joinLines(street.ways.map((way) => roads.ways[way]?.line).filter(Boolean)).map((line) =>
        feature("LineString", line, { name: streetName(street, roads), generated: street.name !== null })))),
    buildings: collection(own.properties.flatMap((property, index) =>
      property.buildings.map((shape) => feature("MultiPolygon", shape, { index, state: property.state })))),
    numbers: collection(own.properties.flatMap((property, index) =>
      property.number === null ? [] : [feature("Point", property.at, { index, number: property.number })])),
  };
}
