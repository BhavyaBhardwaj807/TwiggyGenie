export function allowed(path: string, method: string) {
  const routes: Record<string, RegExp> = {
    GET: /^(me(\/preferences)?|catalogue|cart|orders(\/[a-f0-9]{32})?|restaurants(\/R\d{3}\/menu)?|chat\/conversations(\/[a-f0-9]{32})?)$/,
    POST: /^(cart\/bags|voice\/(transcribe|synthesize)|auth\/(register|login|logout)|me\/(preferences|mcp-token)|cart\/items(\/D\d{4}\/replace)?|orders\/[a-f0-9]{32}\/cancel|chat\/conversations(\/[a-f0-9]{32}\/messages)?)$/,
    PUT: /^(me(\/address|\/restrictions|\/preferences\/[a-f0-9]{32})?|cart\/items\/D\d{4})$/,
    DELETE: /^(cart(\/items\/D\d{4})?|me\/preferences\/[a-f0-9]{32})$/,
  };
  return !!routes[method]?.test(path);
}
export function safeOrigin(
  origin: string | null,
  expected: string,
  header: string | null,
) {
  return origin === expected && header === "web";
}
