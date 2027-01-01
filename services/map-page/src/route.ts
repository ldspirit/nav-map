/** Asks the local routing service for one route and keeps what the page needs. */
import { distanceM } from "../public/search.js";
import type { Point } from "./pack.ts";

export const MODES = { car: "auto", motorcycle: "motorcycle", foot: "pedestrian" } as const;
export type Mode = keyof typeof MODES;
export const isMode = (value: string): value is Mode => Object.hasOwn(MODES, value);

export interface Route {
  distance_m: number;
  duration_s: number;
  computed_ms: number;
  language: string;
  /** Distance from each end of the route to the point that was asked for. */
  start_gap_m: number;
  end_gap_m: number;
  steps: { text: string; distance_m: number }[];
  line: Point[];
}

/** The routing service works, but no road connects the two points. */
export class NoRouteError extends Error {}

interface Trip {
  language: string;
  summary: { length: number; time: number };
  legs: { shape: string; maneuvers: { instruction: string; length: number }[] }[];
}

/** Valhalla's compact line format: differences between points, six decimals. */
export function decodeLine(shape: string): Point[] {
  const points: Point[] = [];
  let [lat, lon, index] = [0, 0, 0];
  const next = (): number => {
    let [result, shift, byte] = [0, 0, 0];
    do {
      byte = shape.charCodeAt(index++) - 63;
      result |= (byte & 31) << shift;
      shift += 5;
    } while (byte >= 32);
    return result & 1 ? ~(result >> 1) : result >> 1;
  };
  while (index < shape.length) {
    lat += next();
    lon += next();
    points.push([lon / 1e6, lat / 1e6]);
  }
  return points;
}

export async function findRoute(
  service: string,
  from: Point,
  to: Point,
  mode: Mode,
  language: string,
): Promise<Route> {
  const started = performance.now();
  const response = await fetch(`${service}/route`, {
    method: "POST",
    body: JSON.stringify({
      locations: [from, to].map(([lon, lat]) => ({ lon, lat })),
      costing: MODES[mode],
      units: "kilometers",
      language,
    }),
    signal: AbortSignal.timeout(20_000),
  });
  if (response.status === 400) throw new NoRouteError(await response.text());
  if (!response.ok) throw new Error(`the routing service answered ${response.status}`);
  const { trip } = (await response.json()) as { trip: Trip };
  const line = trip.legs.flatMap((leg) => decodeLine(leg.shape));
  const [first, last] = [line[0], line.at(-1)];
  if (!first || !last) throw new NoRouteError("the route has no line");
  return {
    distance_m: Math.round(trip.summary.length * 1000),
    duration_s: Math.round(trip.summary.time),
    computed_ms: Math.round(performance.now() - started),
    language: trip.language,
    start_gap_m: Math.round(distanceM(from, first)),
    end_gap_m: Math.round(distanceM(to, last)),
    steps: trip.legs.flatMap((leg) =>
      leg.maneuvers.map((step) => ({ text: step.instruction, distance_m: Math.round(step.length * 1000) })),
    ),
    line,
  };
}
