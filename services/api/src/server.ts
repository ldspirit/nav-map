import Fastify, { type FastifyInstance } from "fastify";
import pg from "pg";
import type { Config } from "./config.ts";
import { assertDatabase } from "./db/guard.ts";

/** A pool that survives losing an idle connection; without the listener Node.js would exit. */
export function createPool(url: string): pg.Pool {
  const pool = new pg.Pool({ connectionString: url });
  pool.on("error", (error) => console.error(`idle database connection lost: ${error.message}`));
  return pool;
}

/** Builds the API. It checks both databases first and does not start against a wrong one. */
export async function buildServer(config: Config): Promise<FastifyInstance> {
  const platform = createPool(config.platformUrl);
  const osm = createPool(config.osmUrl);
  const close = () => Promise.all([platform.end(), osm.end()]);
  try {
    await assertDatabase(platform, config.environment, "platform");
    await assertDatabase(osm, config.environment, "osm");
  } catch (error) {
    await close();
    throw error;
  }
  const app = Fastify({ logger: false });
  app.addHook("onClose", async () => {
    await close();
  });
  app.get("/health", async () => ({ status: "ok" }));
  return app;
}
