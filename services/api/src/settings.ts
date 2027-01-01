import type { Queryable } from "./db/guard.ts";

/** A price, limit or duration nobody has set. There is no fallback value anywhere. */
export class MissingSettingError extends Error {}

export type SettingValue = number | boolean | string;

/**
 * Reads a setting for a country, or the general value when the country has none. It is
 * read from the database each time, so a change applies at once.
 */
export async function readSetting(
  db: Queryable,
  key: string,
  country: string | null,
): Promise<SettingValue> {
  const { rows } = await db.query(
    `select value from ops.setting
      where key = $1 and (country = $2 or country is null)
      order by country nulls last limit 1`,
    [key, country],
  );
  if (rows.length === 0) {
    throw new MissingSettingError(`setting ${key} has no value${country ? ` for ${country}` : ""}`);
  }
  return rows[0].value as SettingValue;
}

export interface Price {
  currency: string;
  /** Whole number in the currency's smallest unit, as text: it can exceed a JS integer. */
  amountMinor: string;
}

export async function readPrice(
  db: Queryable,
  plan: string,
  country: string,
  component: "base" | "member" | "property",
  period: "month" | "year",
  at: Date,
): Promise<Price> {
  const { rows } = await db.query(
    `select p.currency, p.amount_minor::text as amount
       from billing.price p join billing.plan l on l.id = p.plan_id
      where l.code = $1 and p.country = $2 and p.component = $3 and p.period = $4
        and p.valid_from <= $5
      order by p.valid_from desc limit 1`,
    [plan, country, component, period, at],
  );
  if (rows.length === 0) {
    throw new MissingSettingError(`no ${component} price per ${period} for plan ${plan} in ${country}`);
  }
  return { currency: rows[0].currency, amountMinor: rows[0].amount };
}

export interface Actor {
  kind: "account" | "administrator" | "system";
  ref: string | null;
}

/** Changes a setting and writes its audit event in one database call. */
export async function changeSetting(
  db: Queryable,
  key: string,
  country: string | null,
  value: SettingValue,
  actor: Actor,
  reason: string,
): Promise<void> {
  await db.query("select ops.change_setting($1, $2, $3::jsonb, $4, $5, $6)", [
    key, country, JSON.stringify(value), actor.kind, actor.ref, reason,
  ]);
}
