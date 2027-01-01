import { setting } from "../../map-page/src/setting.ts";
import { buildPreviewServer } from "./server.ts";

const app = buildPreviewServer(setting("NAVMAP_PREVIEW"), setting("NAVMAP_PACK"));
// This machine only, always: reserved numbers are private (requirements, geographic house numbering).
const address = await app.listen({ host: "127.0.0.1", port: Number(setting("NAVMAP_PORT")) });
console.log(`private preview, test data: ${address}`);
for (const signal of ["SIGINT", "SIGTERM"] as const) process.once(signal, () => void app.close());
