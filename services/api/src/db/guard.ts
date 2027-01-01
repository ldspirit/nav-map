import type { Environment } from "../config.ts";

/** The part of a pg client or pool used here, so callers can pass either. */
export interface Queryable {
  query(text: string, values?: unknown[]): Promise<{ rows: any[] }>;
}

export type DatabaseKind = "platform" | "osm";

export class WrongDatabaseError extends Error {}

/**
 * Refuses a database that is not marked as this environment's own. A database without a
 * readable marker is refused too.
 */
export async function assertDatabase(
  db: Queryable,
  environment: Environment,
  kind: DatabaseKind,
): Promise<void> {
  let marker: { name: string; kind: string } | undefined;
  try {
    marker = (await db.query("select name, kind from ops.environment")).rows[0];
  } catch (cause) {
    throw new WrongDatabaseError("the database has no readable environment marker", { cause });
  }
  if (!marker) throw new WrongDatabaseError("the database has an empty environment marker");
  if (marker.name !== environment || marker.kind !== kind) {
    throw new WrongDatabaseError(
      `expected the ${environment} ${kind} database, found ${marker.name} ${marker.kind}`,
    );
  }
}
