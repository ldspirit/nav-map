import { loadConfig } from "./config.ts";
import { buildServer } from "./server.ts";

const config = loadConfig(process.env);
const app = await buildServer(config);
// This machine only. Serving other machines is a deployment decision (gate G5).
await app.listen({ host: "127.0.0.1", port: config.port });
