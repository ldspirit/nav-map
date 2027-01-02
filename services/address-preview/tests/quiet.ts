/**
 * The two tests that read the real export. Generated names and reserved numbers are private,
 * and the log of this repository's checks is public. An error of the browser tool can quote the
 * page, and one of JSON.parse the file. So only the kind of an error and the lines of the tests
 * are shown. A failed comparison stays as it is: these tests compare counts and yes or no only.
 * NAVMAP_SHOW_PRIVATE=1 shows everything, for work on one's own machine.
 */
export function quiet(error: unknown): unknown {
  if (process.env["NAVMAP_SHOW_PRIVATE"] === "1") return error;
  if (error instanceof Error && error.name === "AssertionError") return error;
  const places = error instanceof Error ? (error.stack ?? "").match(/[\w.-]+\.(ts|js|mjs):\d+:\d+/g) ?? [] : [];
  const kind = error instanceof Error && /^\w+$/.test(error.name) ? error.name : "Error";
  const shown = new Error(`${kind} at ${[...new Set(places)].slice(0, 6).join(", ") || "an unknown place"}`
    + " (its message is private, see quiet.ts)");
  delete shown.stack;
  return shown;
}

/** Runs a test, or reads a file, without showing a private value when it fails. */
export const quietly = <Values extends unknown[], Result>(work: (...values: Values) => Result | Promise<Result>) =>
  async (...values: Values): Promise<Result> => {
    try {
      return await work(...values);
    } catch (error) {
      throw quiet(error);
    }
  };
