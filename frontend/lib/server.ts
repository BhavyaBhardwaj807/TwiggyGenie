import { z } from "zod";
function endpoint(raw: string) {
  const url = new URL(z.url().parse(raw));
  if (
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    !(
      url.protocol === "https:" ||
      (url.protocol === "http:" &&
        ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))
    )
  )
    throw Error("Invalid service URL");
  return url.toString().replace(/\/$/, "");
}
export const backend = endpoint(
  process.env.TWIGGY_API_URL ?? "http://127.0.0.1:8000",
);
export const mcp = endpoint(process.env.MCP_PUBLIC_URL ?? backend + "/mcp");
export const session = "twiggy_session";
export function now() {
  return Date.now();
}
export function claims(jwt: string) {
  try {
    return z
      .object({ sub: z.string().regex(/^[a-f0-9]{32}$/), exp: z.number() })
      .parse(
        JSON.parse(Buffer.from(jwt.split(".")[1], "base64url").toString()),
      );
  } catch {
    return null;
  }
}
