/** The parts of milestone 1 that need no database. */
import { expect, test, vi } from "vitest";
import { ConfigError, loadConfig } from "../src/config.ts";
import { assertDatabase, WrongDatabaseError, type Queryable } from "../src/db/guard.ts";
import { databaseUrl, migrateDown } from "../src/db/bootstrap.ts";
import { createPool } from "../src/server.ts";
import { MissingSettingError, readPrice, readSetting } from "../src/settings.ts";

const answering = (rows: unknown[]): Queryable => ({ query: async () => ({ rows }) });

const complete = {
  NAVMAP_ENV: "testing", NAVMAP_PORT: "0",
  NAVMAP_PLATFORM_URL: "postgres://x/a", NAVMAP_OSM_URL: "postgres://x/b",
};

test("M1 local: configuration names whatever is missing and has no defaults", () => {
  expect(loadConfig(complete).environment).toBe("testing");
  for (const name of Object.keys(complete)) {
    expect(() => loadConfig({ ...complete, [name]: undefined })).toThrow(name);
  }
  expect(() => loadConfig({ ...complete, NAVMAP_ENV: "test" })).toThrow(ConfigError);
  expect(() => loadConfig({ ...complete, NAVMAP_PORT: "99999" })).toThrow(ConfigError);
});

test("M1 local: the guard refuses a wrong, empty or unreadable marker", async () => {
  const marker = (name: string, kind: string) => answering([{ name, kind }]);
  await assertDatabase(marker("testing", "osm"), "testing", "osm");
  const unreadable: Queryable = { query: async () => { throw new Error("no such table"); } };
  for (const db of [marker("production", "osm"), marker("development", "osm"),
    marker("testing", "platform"), answering([]), unreadable]) {
    await expect(assertDatabase(db, "testing", "osm")).rejects.toThrow(WrongDatabaseError);
  }
});

test("M1 local: a setting or price without a value is an error", async () => {
  await expect(readSetting(answering([]), "grace_period", "BF")).rejects.toThrow(MissingSettingError);
  await expect(readPrice(answering([]), "p", "BF", "base", "year", new Date()))
    .rejects.toThrow(MissingSettingError);
});

test("M1 local: a full rollback is refused outside testing", async () => {
  await expect(migrateDown("platform", "postgres://unused/x", "production")).rejects.toThrow("testing only");
});

test("M1 local: losing an idle connection does not stop the process", async () => {
  const log = vi.spyOn(console, "error").mockImplementation(() => {});
  const pool = createPool("postgres://unused/x");
  expect(() => pool.emit("error", new Error("gone"), undefined as never)).not.toThrow();
  expect(log).toHaveBeenCalledOnce();
  log.mockRestore();
  await pool.end();
});

test("M1 local: an address keeps awkward password characters intact", () => {
  const url = new URL(databaseUrl("postgres://a:b@h:5/postgres?x=1", "db", "u", "p@s/s%:#"));
  expect(decodeURIComponent(url.password)).toBe("p@s/s%:#");
  expect([url.username, url.pathname, url.host, url.search]).toEqual(["u", "/db", "h:5", "?x=1"]);
});
