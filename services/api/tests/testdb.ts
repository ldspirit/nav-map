/** Test databases. Needs NAVMAP_TEST_ADMIN_URL; only ever touches the "testing" ones. */
import { randomBytes } from "node:crypto";
import pg from "pg";
import {
  bootstrap, databaseName, databaseUrl, loginName, migrateUp, type Role,
} from "../src/db/bootstrap.ts";
import type { DatabaseKind } from "../src/db/guard.ts";

export const ADMIN_URL = process.env["NAVMAP_TEST_ADMIN_URL"] ?? "";

const passwords = new Map<string, string>();
const password = (kind: DatabaseKind, role: Role): string => {
  const key = `${kind}:${role}`;
  let value = passwords.get(key);
  if (!value) passwords.set(key, (value = randomBytes(18).toString("base64url")));
  return value;
};

/** Connection address of a role, optionally aimed at the other database. */
export const urlFor = (kind: DatabaseKind, role: Role, target: DatabaseKind = kind): string =>
  databaseUrl(ADMIN_URL, databaseName(target, "testing"),
    loginName(kind, role, "testing"), password(kind, role));

export const adminUrl = (kind: DatabaseKind): string =>
  databaseUrl(ADMIN_URL, databaseName(kind, "testing"));

export async function connect(url: string): Promise<pg.Client> {
  const client = new pg.Client({ connectionString: url });
  await client.connect();
  return client;
}

/** Drops and recreates the empty test databases and their roles' passwords. */
export async function freshDatabases(): Promise<void> {
  const admin = await connect(ADMIN_URL);
  try {
    for (const kind of ["platform", "osm"] as const) {
      await admin.query(`drop database if exists ${databaseName(kind, "testing")} with (force)`);
    }
  } finally {
    await admin.end();
  }
  await bootstrap(ADMIN_URL, "testing", password);
}

export async function freshMigrated(): Promise<void> {
  await freshDatabases();
  await migrateUp("platform", urlFor("platform", "owner"), "testing");
  await migrateUp("osm", urlFor("osm", "owner"), "testing");
}

/** Everything the migrations define, as text, without object numbers that vary per run. */
export async function schemaFingerprint(client: pg.Client): Promise<string[]> {
  const own = `n.nspname not in ('pg_catalog', 'information_schema', 'pg_toast')
    and n.nspname not like 'pg\\_temp%' and n.nspname not like 'pg\\_toast\\_temp%'`;
  const notExtension = (oid: string, catalog: string) =>
    `not exists (select 1 from pg_depend d where d.objid = ${oid}
       and d.classid = '${catalog}'::regclass and d.deptype = 'e')`;
  const notDbmate = "c.relname not like 'schema_migrations%'";
  const { rows } = await client.query(`
    select 'schema ' || n.nspname || ' ' || coalesce(n.nspacl::text, '') as item
      from pg_namespace n where ${own} and n.nspname <> 'public'
    union all
    select 'relation ' || n.nspname || '.' || c.relname || ' ' || c.relkind::text || ' '
        || coalesce(c.relacl::text, '')
      from pg_class c join pg_namespace n on n.oid = c.relnamespace
      where ${own} and ${notDbmate} and ${notExtension("c.oid", "pg_class")}
    union all
    select 'column ' || n.nspname || '.' || c.relname || '.' || a.attname || ' ' || a.attnum || ' '
        || format_type(a.atttypid, a.atttypmod) || ' ' || a.attnotnull::text || ' '
        || coalesce(pg_get_expr(ad.adbin, ad.adrelid), '') || ' ' || coalesce(a.attacl::text, '')
      from pg_attribute a join pg_class c on c.oid = a.attrelid
      join pg_namespace n on n.oid = c.relnamespace
      left join pg_attrdef ad on ad.adrelid = a.attrelid and ad.adnum = a.attnum
      where ${own} and ${notDbmate} and a.attnum > 0 and not a.attisdropped
        and c.relkind in ('r', 'p', 'v') and ${notExtension("c.oid", "pg_class")}
    union all
    select 'constraint ' || n.nspname || '.' || c.relname || '.' || k.conname || ' '
        || pg_get_constraintdef(k.oid)
      from pg_constraint k join pg_class c on c.oid = k.conrelid
      join pg_namespace n on n.oid = c.relnamespace
      where ${own} and ${notDbmate} and ${notExtension("c.oid", "pg_class")}
    union all
    select 'index ' || pg_get_indexdef(i.indexrelid)
      from pg_index i join pg_class c on c.oid = i.indrelid
      join pg_namespace n on n.oid = c.relnamespace
      where ${own} and ${notDbmate} and ${notExtension("c.oid", "pg_class")}
    union all
    select 'trigger ' || pg_get_triggerdef(t.oid)
      from pg_trigger t join pg_class c on c.oid = t.tgrelid
      join pg_namespace n on n.oid = c.relnamespace
      where ${own} and not t.tgisinternal and ${notExtension("c.oid", "pg_class")}
    union all
    select 'function ' || pg_get_functiondef(p.oid) || ' ' || coalesce(p.proacl::text, '')
      from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where ${own} and p.prokind = 'f' and ${notExtension("p.oid", "pg_proc")}`);
  return rows.map((row) => row.item as string).sort();
}
