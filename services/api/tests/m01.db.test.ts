/** Milestone 1 acceptance tests T1 to T7, against real databases. */
import type pg from "pg";
import { afterAll, beforeAll, describe, expect, test } from "vitest";
import { migrateDown, migrateUp } from "../src/db/bootstrap.ts";
import { WrongDatabaseError } from "../src/db/guard.ts";
import { buildServer } from "../src/server.ts";
import { changeSetting, MissingSettingError, readPrice, readSetting } from "../src/settings.ts";
import {
  ADMIN_URL, adminUrl, connect, freshDatabases, freshMigrated, schemaFingerprint, urlFor,
} from "./testdb.ts";

// scripts/accept.sh reports these tests as blocked when there is no database.
describe.skipIf(!ADMIN_URL)("M1", () => {
  let admin: pg.Client; // superuser, used only to look at what other roles cannot see
  let app: pg.Client;

  const system = { kind: "system", ref: null } as const;
  const one = async (sql: string, values: unknown[] = []): Promise<string> =>
    Object.values((await admin.query(sql, values)).rows[0])[0] as string;

  const provenance = () =>
    one(`insert into place.provenance (source, licence, obtained_on)
      values ('field_survey', 'proprietary', '2027-01-01') returning id`);
  const street = async () =>
    one(`insert into place.street (country, name_source, name, street_type, numbering_start,
        direction, provenance_id)
      values ('BF', 'generated', 'Invented', 'street', 'SRID=4326;POINT(-1.5 12.3)',
        'north_to_south', $1) returning id`, [await provenance()]);
  const property = async () =>
    one(`insert into place.property (country, location, provenance_id)
      values ('BF', 'SRID=4326;POINT(-1.5 12.3)', $1) returning id`, [await provenance()]);
  const unit = (propertyId: string, designator = "", kind = "residential", state = "active") =>
    one(`insert into place.unit (property_id, designator, kind, state)
      values ($1, $2, $3, $4) returning id`, [propertyId, designator, kind, state]);
  const number = (streetId: string, propertyId: string, value: number, suffix = "") =>
    one(`insert into place.address_number (street_id, property_id, source, number, suffix, side, distance_m)
      values ($1, $2, 'platform', $3, $4, $5, 10) returning id`,
      [streetId, propertyId, value, suffix, value % 2 ? "left" : "right"]);
  const pNumber = (propertyId: string, unitId: string, value: string) =>
    one(`insert into place.p_number (property_id, unit_id, value, state)
      values ($1, $2, $3, 'active') returning value`, [propertyId, unitId, value]);
  const violates = (constraint: string) => expect.objectContaining({ constraint });

  beforeAll(freshDatabases);

  test("T1 both databases migrate up, down and up again to the same schema", async () => {
    for (const kind of ["platform", "osm"] as const) {
      const owner = urlFor(kind, "owner");
      const look = await connect(adminUrl(kind));
      try {
        const empty = await schemaFingerprint(look);
        await migrateUp(kind, owner, "testing");
        const first = await schemaFingerprint(look);
        expect(first.length).toBeGreaterThan(empty.length + 30);
        await migrateDown(kind, owner, "testing");
        expect(await schemaFingerprint(look)).toEqual(empty);
        await migrateUp(kind, owner, "testing");
        expect(await schemaFingerprint(look)).toEqual(first);
      } finally {
        await look.end();
      }
    }
  });

  describe("with migrated databases", () => {
    beforeAll(async () => {
      await freshMigrated();
      admin = await connect(adminUrl("platform"));
      app = await connect(urlFor("platform", "app"));
    });
    afterAll(async () => {
      await app?.end();
      await admin?.end();
    });

    test("T2 each role is refused by the other database, and nothing links the two", async () => {
      for (const [kind, other, roles] of [
        ["platform", "osm", ["owner", "app", "state"]],
        ["osm", "platform", ["owner", "app", "import"]],
      ] as const) {
        for (const role of roles) {
          await (await connect(urlFor(kind, role))).end();
          await expect(connect(urlFor(kind, role, other)), `${kind} ${role}`)
            .rejects.toMatchObject({ code: "42501" });
        }
        const look = await connect(adminUrl(kind));
        const owner = await connect(urlFor(kind, "owner"));
        try {
          const links = await look.query(
            `select extname from pg_extension where extname = 'dblink' or extname like '%fdw%'
             union all select srvname from pg_foreign_server`);
          expect(links.rows).toEqual([]);
          for (const extension of ["dblink", "postgres_fdw"]) {
            await expect(owner.query(`create extension ${extension}`)).rejects.toMatchObject({ code: "42501" });
          }
        } finally {
          await owner.end();
          await look.end();
        }
      }
    });

    test("T3 numbers and P-numbers are never shared or reused, and a property can be mixed-use", async () => {
      const [streetId, first, second] = [await street(), await property(), await property()];
      const stored = await number(streetId, first, 5);
      await expect(number(streetId, second, 5)).rejects.toEqual(violates("address_number_never_shared"));
      await number(streetId, second, 5, "A");
      for (const change of ["name = 'Other'", "street_type = 'lane'", "direction = 'east_to_west'"]) {
        await expect(admin.query(`update place.street set ${change} where id = $1`, [streetId]), change)
          .rejects.toThrow("permanent");
      }

      // Still refused after the first holder's number is superseded, moved or deleted.
      await admin.query("update place.address_number set superseded_at = now() where id = $1", [stored]);
      await expect(number(streetId, await property(), 5)).rejects.toEqual(violates("address_number_never_shared"));
      await expect(admin.query("update place.address_number set property_id = $1 where id = $2", [second, stored]))
        .rejects.toThrow("never changed");
      await expect(admin.query("delete from place.address_number where id = $1", [stored]))
        .rejects.toThrow("not allowed");

      const home = await unit(first, "A");
      const shop = await unit(first, "Shop", "commercial");
      await pNumber(first, home, "P1234567");
      await admin.query("update place.p_number set state = 'retired' where property_id = $1", [first]);
      await expect(pNumber(first, home, "P1234567")).rejects.toEqual(violates("p_number_never_reused"));
      await expect(pNumber(first, shop, "P7654321")).rejects.toEqual(violates("p_number_unit"));
      expect(await one("select count(distinct kind) from place.unit where property_id = $1", [first])).toBe("2");
    });

    test("T4 deleting a person removes every personal value and keeps the place", async () => {
      const invented = {
        email: "awa.invented@example.test", phone: "test-contact-0001",
        name: "Awa Invented", device: "Awa test device", share: "Awa birthday party",
      };
      const [streetId, propertyId] = [await street(), await property()];
      const unitId = await unit(propertyId);
      const shared = await unit(propertyId, "B");
      const numberId = await number(streetId, propertyId, 7);
      const account = await one(
        `insert into person.account (email, phone, display_name, residence_country)
         values ($1, $2, $3, 'BF') returning id`, [invented.email, invented.phone, invented.name]);
      const neighbour = await one(
        "insert into person.account (email) values ('neighbour@example.test') returning id");
      await admin.query("insert into person.device (account_id, label) values ($1, $2)", [account, invented.device]);
      await admin.query(
        `insert into person.temporary_share (account_id, token_hash, label, location, expires_at)
         values ($1, sha256('invented'), $2, 'SRID=4326;POINT(-1.5 12.3)', now() + interval '1 hour')`,
        [account, invented.share]);
      await admin.query(
        `insert into person.verification (account_id, kind, badge, unit_id) values ($1, 'residential', 'gold', $2)`,
        [account, unitId]);
      const contribution = await one(
        `insert into place.contribution (kind, geometry, provenance_id)
         values ('building', 'SRID=4326;POINT(-1.5 12.3)', $1) returning id`, [await provenance()]);
      await admin.query("insert into person.contribution_author values ($1, $2)", [contribution, account]);

      const occupy = async (who: string, where: string, value: string) => {
        await pNumber(propertyId, where, value);
        return one(`insert into person.occupancy (account_id, property_id, p_number)
          values ($1, $2, $3) returning id`, [who, propertyId, value]);
      };
      const occupancy = await occupy(account, unitId, "P1000001");
      await occupy(account, shared, "P1000002");
      await occupy(neighbour, shared, "P1000003");
      await occupy(account, shared, "P1000004");
      await admin.query("update place.p_number set state = 'retired', state_changed_at = '2021-01-01' where value = 'P1000004'");

      const plan = await one("insert into billing.plan (code, kind) values ('t4', 'family') returning id");
      const payer = await one(
        "insert into billing.payer (account_id, billing_country) values ($1, 'BF') returning id", [account]);
      const family = await one(
        "insert into billing.family_plan (payer_id, plan_id) values ($1, $2) returning id", [payer, plan]);
      await admin.query("insert into billing.family_member values ($1, $2), ($1, $3)", [family, account, neighbour]);
      const subscription = await one(
        `insert into billing.subscription (payer_id, plan_id, unit_id, occupancy_id, origin, period_start, period_end)
         values ($1, $2, $3, $4, 'payment', now(), now() + interval '1 year') returning id`,
        [payer, plan, unitId, occupancy]);
      await admin.query(
        `insert into billing.payment (subscription_id, provider, provider_ref, status, currency, amount_minor)
         values ($1, 'simulator', 'SIM-T4', 'succeeded', 'XOF', 1)`, [subscription]);

      await app.query("select person.delete_account($1, 'system', null, $2)",
        [account, `requested by ${invented.email}`]);

      // Every row of every table, as text. The account id may stay only in the audit log.
      const tables = await admin.query(
        `select format('%I.%I', schemaname, tablename) as name from pg_tables
          where schemaname in ('ops', 'place', 'person', 'billing')`);
      expect(tables.rows.length).toBeGreaterThan(20);
      for (const { name } of tables.rows) {
        const text = (await admin.query(`select t::text as row from ${name} t`)).rows.map((r) => r.row).join("\n");
        for (const value of Object.values(invented)) expect(text, name).not.toContain(value);
        if (name !== "ops.audit_event") expect(text, name).not.toContain(account);
      }

      await admin.query("insert into person.account (email) values ('other@example.test')");
      // The freed P-number cannot go to somebody else, nor can a living neighbour's.
      for (const sql of [
        `insert into person.occupancy (account_id, property_id, p_number) values ('${neighbour}', '${propertyId}', 'P1000001')`,
        `update person.occupancy set p_number = 'P1000001' where account_id = '${neighbour}'`,
        `insert into person.occupancy (account_id, property_id, p_number) values ('${neighbour}', '${propertyId}', 'P1000004')`,
        `update person.occupancy set account_id = (select id from person.account where email = 'other@example.test')
          where account_id = '${neighbour}'`,
      ]) {
        await expect(app.query(sql), sql).rejects.toThrow("never given to another person");
      }
      // Each state change has its own event, which names the row and not the P-number.
      const events = await admin.query(
        `select e.action, e.before_value ->> 'state' as before, e.after_value ->> 'state' as after
           from ops.audit_event e
          where e.entity_ref in (select id from place.p_number where property_id = $1
            union select id from place.unit where property_id = $1)
          order by e.action, e.id`, [propertyId]);
      expect(events.rows).toEqual([
        { action: "p_number.state", before: "active", after: "retired" },
        { action: "p_number.state", before: "active", after: "retired" },
        { action: "unit.state", before: "active", after: "inactive" },
      ]);

      // The number that was already retired keeps its date, and nobody else can receive it.
      expect(await one("select state_changed_at < '2021-01-03' from place.p_number where value = 'P1000004'")).toBe(true);

      expect(await one("select count(*) from place.property where id = $1", [propertyId])).toBe("1");
      expect(await one("select number from place.address_number where id = $1", [numberId])).toBe(7);
      expect(await one("select state from place.unit where id = $1", [unitId])).toBe("inactive");
      // The neighbour still lives in the other unit.
      expect(await one("select state from place.unit where id = $1", [shared])).toBe("active");
      expect(await one("select count(*) from person.occupancy where account_id = $1", [neighbour])).toBe("1");
      expect(await one("select count(*) from billing.payment where provider_ref = 'SIM-T4'")).toBe("1");
    });

    test("T5 an audit event cannot be changed or removed and never holds a sensitive value", async () => {
      const secrets = ["awa.secret@example.test", "P4821375", "99 99 99 99 99", "Awa Secret"];
      const id = (await app.query(
        `select ops.write_audit('system', null, 'unit.state', 'unit', gen_random_uuid(), $1, $2, $3,
          '203.0.113.77') as id`,
        ["asked by awa.secret@example.test for p4821375, document 99 99 99 99 99",
          { state: "active", occupant: "Awa Secret", contact: { email: "awa.secret@example.test" } },
          { state: "inactive", p_number: "P4821375", "awa.secret@example.test": true }])).rows[0].id;
      const event = (await admin.query("select * from ops.audit_event where id = $1", [id])).rows[0];
      expect(event.before_value).toEqual({ state: "active", occupant: "[redacted]", contact: "[redacted]" });
      expect(event.after_value).toEqual({ state: "inactive", p_number: "[redacted]", "[redacted]": "[redacted]" });
      expect(event.network).toBe("203.0.113.0/24");
      for (const secret of secrets) {
        expect(JSON.stringify(event).toLowerCase()).not.toContain(secret.toLowerCase());
      }

      // A wrong value in a field that is shown in clear is cleaned too.
      const wrong = (await app.query(
        "select ops.write_audit('system', null, 'unit.state', 'unit', null, null, null, $1) as id",
        [{ state: "P4821375" }])).rows[0].id;
      expect((await admin.query("select after_value from ops.audit_event where id = $1", [wrong])).rows[0].after_value)
        .toEqual({ state: "[redacted]" });
      // The remaining fields refuse anything that is not a row id or a plain name.
      const write = (action: string, entity: string, ref: string | null) =>
        app.query("select ops.write_audit('system', null, $1, $2, $3, null, null, null)", [action, entity, ref]);
      await expect(write("p_number.state", "p_number", "P4821375")).rejects.toMatchObject({ code: "22P02" });
      await expect(write("p_number.P4821375", "p_number", null)).rejects.toMatchObject({ code: "23514" });
      await expect(write("p_number.state", "P4821375", null)).rejects.toMatchObject({ code: "23514" });

      for (const sql of ["update ops.audit_event set reason = 'x'", "delete from ops.audit_event",
        "truncate ops.audit_event", "select * from ops.audit_event",
        "insert into ops.audit_event (actor_kind, action, entity) values ('system', 'x', 'x')",
        "insert into ops.audit_visible_field values ('unit', 'occupant')"]) {
        await expect(app.query(sql), sql).rejects.toMatchObject({ code: "42501" });
      }
      // Even the owner of the table is stopped.
      const owner = await connect(urlFor("platform", "owner"));
      try {
        for (const sql of ["update ops.audit_event set reason = 'x'", "delete from ops.audit_event",
          "truncate ops.audit_event"]) {
          await expect(owner.query(sql), sql).rejects.toThrow("not allowed");
        }
      } finally {
        await owner.end();
      }
    });

    test("T6 a missing value is an error, and a changed one applies at once", async () => {
      // The migrations bring no value and no price of their own.
      expect(await one("select count(*) from ops.setting")).toBe("0");
      await expect(readSetting(app, "grace_period", "BF")).rejects.toThrow(MissingSettingError);
      await changeSetting(app, "grace_period", null, 5, system, "test");
      expect(await readSetting(app, "grace_period", "BF")).toBe(5);
      await changeSetting(app, "grace_period", "BF", 9, system, "test");
      expect(await readSetting(app, "grace_period", "BF")).toBe(9);
      expect(await readSetting(app, "grace_period", "GH")).toBe(5);
      await changeSetting(app, "grace_period", "BF", 11, system, "test");
      expect(await readSetting(app, "grace_period", "BF")).toBe(11);
      expect((await admin.query(
        `select before_value, after_value from ops.audit_event
          where action = 'setting.change' order by id desc limit 1`)).rows[0],
      ).toEqual({
        before_value: { key: "grace_period", country: "BF", value: 9 },
        after_value: { key: "grace_period", country: "BF", value: 11 },
      });

      await expect(changeSetting(app, "grace_period", "BF", "soon", system, "x")).rejects.toThrow("integer");
      await expect(changeSetting(app, "unknown_key", null, 1, system, "x")).rejects.toThrow();
      await expect(app.query("update ops.setting set value = '1'")).rejects.toMatchObject({ code: "42501" });

      const at = new Date();
      await expect(readPrice(app, "t6", "BF", "base", "year", at)).rejects.toThrow(MissingSettingError);
      const plan = await one("insert into billing.plan (code, kind) values ('t6', 'individual') returning id");
      const price = (amount: number, from: string) => admin.query(
        `insert into billing.price (plan_id, country, component, period, currency, amount_minor, valid_from)
         values ($1, 'BF', 'base', 'year', 'XOF', $2, $3)`, [plan, amount, from]);
      await price(111, "2020-01-01");
      expect(await readPrice(app, "t6", "BF", "base", "year", at)).toEqual({ currency: "XOF", amountMinor: "111" });
      await expect(app.query("update billing.price set amount_minor = 0")).rejects.toMatchObject({ code: "42501" });
      await price(222, "2021-01-01");
      expect((await readPrice(app, "t6", "BF", "base", "year", at)).amountMinor).toBe("222");
    });

    test("T7 a service refuses a database marked as another environment", async () => {
      const config = {
        environment: "testing", port: 0,
        platformUrl: urlFor("platform", "app"), osmUrl: urlFor("osm", "app"),
      } as const;
      const server = await buildServer(config);
      expect((await server.inject("/health")).statusCode).toBe(200);
      await server.close();

      await expect(buildServer({ ...config, environment: "production" })).rejects.toThrow(WrongDatabaseError);
      await expect(buildServer({ ...config, environment: "development" })).rejects.toThrow(WrongDatabaseError);
      // The two addresses swapped by mistake.
      await expect(buildServer({ ...config, platformUrl: config.osmUrl, osmUrl: config.platformUrl }))
        .rejects.toThrow(WrongDatabaseError);
      // A service cannot relabel a database to get past the check.
      await expect(app.query("update ops.environment set name = 'production'"))
        .rejects.toMatchObject({ code: "42501" });

      await admin.query("update ops.environment set name = 'production'");
      await expect(buildServer(config)).rejects.toThrow(WrongDatabaseError);
      // Calling it "testing" does not help to roll back or migrate a database marked otherwise.
      for (const migrate of [migrateDown, migrateUp]) {
        await expect(migrate("platform", urlFor("platform", "owner"), "testing")).rejects.toThrow(WrongDatabaseError);
      }
      // A first migration that stopped before writing the marker can simply be run again.
      await admin.query("delete from ops.environment");
      await migrateUp("platform", urlFor("platform", "owner"), "testing");
      expect(await one("select name || ' ' || kind from ops.environment")).toBe("testing platform");
    });
  });
});
