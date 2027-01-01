/** Reads the files of an export (services/pipeline/addressing/preview.py). */
import { readFileSync } from "node:fs";
import { join } from "node:path";

export const LABEL = "DONNÉES DE TEST";

/** The data files of an export folder, by the address under which the page asks for them.
 * A file that does not say it is test data stops the program. */
export function dataFiles(folder: string): Record<string, string> {
  const read = (name: string) => JSON.parse(readFileSync(join(folder, name), "utf8"));
  const labelled = (name: string) => {
    const data = read(name);
    if (data.label !== LABEL) throw new Error(`${name} is not labelled as test data`);
    return data;
  };
  const names = ["preview.json"];
  for (const { key } of labelled("preview.json").districts as { key: string }[]) {
    if (!/^[a-z][a-z0-9-]*$/.test(key)) throw new Error("a district has a wrong key");
    labelled(`own-${key}.json`);
    names.push(`own-${key}.json`, `osm-${key}.json`);
  }
  return Object.fromEntries(names.map((name) => [`/data/${name}`, join(folder, name)]));
}
