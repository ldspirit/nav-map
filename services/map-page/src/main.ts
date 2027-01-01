import { buildPageServer } from "./server.ts";
import { setting } from "./setting.ts";

const app = buildPageServer(setting("NAVMAP_PACK"), setting("NAVMAP_ROUTING_URL"));
// This machine only. Serving other machines is a deployment decision (gate G5).
console.log(`map page: ${await app.listen({ host: "127.0.0.1", port: Number(setting("NAVMAP_PORT")) })}`);
process.on("SIGTERM", () => void app.close());
