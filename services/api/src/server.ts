import Fastify, { type FastifyInstance } from "fastify";
import pg from "pg";
import type { Config } from "./config.ts";
import { assertDatabase } from "./db/guard.ts";

/** Builds the API. It checks both databases first and does not start against a wrong one. */
export async function buildServer(config: Config): Promise<FastifyInstance> {
  const platform = new pg.Pool({ connectionString: config.platformUrl });
  const osm = new pg.Pool({ connectionString: config.osmUrl });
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
