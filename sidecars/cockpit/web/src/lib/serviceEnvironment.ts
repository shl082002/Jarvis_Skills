export function normalizeServiceEnvironment(environment: string | undefined, fallback = "unknown"): string {
  const value = environment?.trim().toLowerCase();
  if (!value) return fallback;
  return value === "local-test" ? "test" : value;
}
