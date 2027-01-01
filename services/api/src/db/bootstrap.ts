/**
 * Creates the two databases of one environment with their roles, and runs migrations.
 *
 * Needs an administrator connection once per environment. Services never use it: they
 * connect with the application roles, which can reach one database each.
 */
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import pg from "pg";
import type { Environment } from "../config.ts";
import { assertDatabase, type DatabaseKind, type Queryable } from "./guard.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../../..");
const KINDS: readonly DatabaseKind[] = ["platform", "osm"];
const EXTENSIONS: Record<DatabaseKind, readonly string[]> = {
  platform: ["postgis"],
  osm: ["postgis", "pg_trgm"],
};
/** Roles that hold privileges. Login roles of each environment are members of these. */
const GROUPS: Record<DatabaseKind, readonly string[]> = {
  platform: ["app", "state"],
  osm: ["app", "import"],
};

export type Role = "owner" | "app" | "state" | "import";
export type Passwords = (kind: DatabaseKind, role: Role) => string;

export const databaseName = (kind: DatabaseKind, environment: Environment): string =>
  `navmap_${kind}_${environment}`;
export const loginName = (kind: DatabaseKind, role: Role, environment: Environment): string =>
  `navmap_${kind}_${role}_${environment}`;

export function databaseUrl(
  adminUrl: string,
  database: string,
  user?: string,
  password?: string,
): string {
  const url = new URL(adminUrl);
  url.pathname = `/${database}`;
  if (user !== undefined) {
    url.username = user;
    url.password = encodeURIComponent(password ?? "");
  }
  return url.toString();
}

async function withClient<T>(url: string, work: (client: pg.Client) => Promise<T>): Promise<T> {
  const client = new pg.Client({ connectionString: url });
  await client.connect();
  try {
    return await work(client);
  } finally {
    await client.end();
  }
}

export async function bootstrap(
  adminUrl: string,
  environment: Environment,
  passwords: Passwords,
): Promise<void> {
  await withClient(adminUrl, async (admin) => {
    const exists = async (sql: string, name: string): Promise<boolean> =>
      (await admin.query(sql, [name])).rows.length > 0;
    const role = (name: string) => exists("select 1 from pg_roles where rolname = $1", name);

    for (const kind of KINDS) {
      for (const group of GROUPS[kind]) {
        const name = `navmap_${kind}_${group}`;
        if (!(await role(name))) await admin.query(`create role ${name} nologin`);
      }
      for (const member of ["owner", ...GROUPS[kind]] as Role[]) {
        const name = loginName(kind, member, environment);
        const verb = (await role(name)) ? "alter" : "create";
        await admin.query(
          `${verb} role ${name} login nosuperuser nocreatedb nocreaterole password ` +
            admin.escapeLiteral(passwords(kind, member)),
        );
        if (member !== "owner") await admin.query(`grant navmap_${kind}_${member} to ${name}`);
      }

      const database = databaseName(kind, environment);
      const owner = loginName(kind, "owner", environment);
      if (!(await exists("select 1 from pg_database where datname = $1", database))) {
        await admin.query(`create database ${database} owner ${owner} template template0`);
      }
      // Without this, every role of the server could connect to every database.
      await admin.query(`revoke all on database ${database} from public`);
      for (const member of GROUPS[kind]) {
        await admin.query(
          `grant connect on database ${database} to ${loginName(kind, member as Role, environment)}`,
        );
      }
      await withClient(databaseUrl(adminUrl, database), async (inside) => {
        for (const extension of EXTENSIONS[kind]) {
          await inside.query(`create extension if not exists ${extension}`);
        }
      });
    }
  });
}

function dbmate(kind: DatabaseKind, ownerUrl: string, command: "up" | "down"): string {
  const url = new URL(ownerUrl);
  if (!url.searchParams.has("sslmode")) url.searchParams.set("sslmode", "disable");
  const cli = createRequire(import.meta.url).resolve("dbmate/dist/cli.js");
  const result = spawnSync(
    process.execPath,
    [cli, "--migrations-dir", join(ROOT, "db", kind, "migrations"), "--no-dump-schema", command],
    // The address goes through the environment, so a password never shows in a process list.
    { env: { ...process.env, DATABASE_URL: url.toString() }, encoding: "utf8" },
  );
  if (result.status !== 0) {
    throw new Error(`dbmate ${command} failed for ${kind}:\n${result.stdout}${result.stderr}`);
  }
  return result.stdout + result.stderr;
}

/** A first migration that stopped halfway leaves the marker table empty: that is not marked. */
const isMarked = async (db: Queryable): Promise<boolean> => {
  const table = await db.query("select to_regclass('ops.environment') is not null as found");
  return table.rows[0].found && (await db.query("select 1 from ops.environment")).rows.length > 0;
};

/** Applies new migrations. A database already marked for another environment is refused. */
export async function migrateUp(
  kind: DatabaseKind,
  ownerUrl: string,
  environment: Environment,
): Promise<void> {
  await withClient(ownerUrl, async (owner) => {
    if (await isMarked(owner)) await assertDatabase(owner, environment, kind);
  });
  dbmate(kind, ownerUrl, "up");
  await withClient(ownerUrl, async (owner) => {
    await owner.query(
      "insert into ops.environment (name, kind) values ($1, $2) on conflict (only_row) do nothing",
      [environment, kind],
    );
    await assertDatabase(owner, environment, kind);
  });
}

/**
 * Rolls back every migration, which deletes all data. Both the caller and the database's own
 * marker must say "testing".
 */
export async function migrateDown(
  kind: DatabaseKind,
  ownerUrl: string,
  environment: Environment,
): Promise<void> {
  if (environment !== "testing") throw new Error("rolling back everything is for testing only");
  await withClient(ownerUrl, (owner) => assertDatabase(owner, environment, kind));
  const applied = () =>
    withClient(ownerUrl, async (owner) =>
      Number((await owner.query("select count(*) as n from schema_migrations")).rows[0].n),
    );
  for (let left = await applied(); left > 0; left = await applied()) dbmate(kind, ownerUrl, "down");
}
