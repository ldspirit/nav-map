/** Creates the empty test databases for the pipeline's tests and prints their addresses. */
import { adminUrl, freshMigrated, urlFor } from "./testdb.ts";

await freshMigrated();
console.log(JSON.stringify({
  import: urlFor("osm", "import"),
  app: urlFor("osm", "app"),
  importOnPlatform: urlFor("osm", "import", "platform"),
  platformOwner: urlFor("platform", "owner"),
  platformApp: urlFor("platform", "app"),
  platformState: urlFor("platform", "state"),
  osmAdmin: adminUrl("osm"),
  platformAdmin: adminUrl("platform"),
}));
