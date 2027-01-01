/** Process configuration. Everything comes from the environment; nothing has a default. */

export const ENVIRONMENTS = ["development", "testing", "production"] as const;
export type Environment = (typeof ENVIRONMENTS)[number];

export interface Config {
  environment: Environment;
  platformUrl: string;
  osmUrl: string;
  port: number;
}

export class ConfigError extends Error {}

export function parseEnvironment(value: string | undefined): Environment {
  const found = ENVIRONMENTS.find((name) => name === value);
  if (!found) throw new ConfigError(`NAVMAP_ENV must be one of ${ENVIRONMENTS.join(", ")}`);
  return found;
}

export function loadConfig(source: Record<string, string | undefined>): Config {
  const required = (name: string): string => {
    const value = source[name];
    if (!value) throw new ConfigError(`${name} is not set`);
    return value;
  };
  const port = Number(required("NAVMAP_PORT"));
  if (!Number.isInteger(port) || port < 0 || port > 65535) {
    throw new ConfigError("NAVMAP_PORT must be a port number");
  }
  return {
    environment: parseEnvironment(source["NAVMAP_ENV"]),
    platformUrl: required("NAVMAP_PLATFORM_URL"),
    osmUrl: required("NAVMAP_OSM_URL"),
    port,
  };
}
