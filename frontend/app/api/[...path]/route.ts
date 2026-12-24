import { NextRequest, NextResponse } from "next/server";
import { backend, session, claims } from "@/lib/server";
import { allowed, safeOrigin } from "@/lib/security";
export const dynamic = "force-dynamic";
export const runtime = "nodejs";
function fail(code: string, status: number) {
  return NextResponse.json({ error: { code } }, { status });
}
async function route(
  req: NextRequest,
  ctx: { params: Promise<{ path: string[] }> },
) {
  const path = (await ctx.params).path.join("/"),
    method = req.method;
  if (!allowed(path, method)) return fail("NOT_FOUND", 404);
  const origin = process.env.APP_ORIGIN ?? req.nextUrl.origin;
  if (
    method !== "GET" &&
    !safeOrigin(req.headers.get("origin"), origin, req.headers.get("x-twiggy"))
  )
    return fail("ORIGIN_DENIED", 403);
  const auth = path.startsWith("auth/"),
    jwt = req.cookies.get(session)?.value,
    owner = jwt && claims(jwt);
  if (path === "auth/logout") {
    const out = NextResponse.json({ ok: true });
    out.cookies.delete(session);
    return out;
  }
  if (!auth && (!owner || owner.exp * 1000 <= Date.now()))
    return fail("AUTH_REQUIRED", 401);
  if (!auth && owner && req.headers.get("x-account") !== owner.sub)
    return fail("ACCOUNT_CHANGED", 401);
  const headers: Record<string, string> = {
    "content-type": "application/json",
  };
  if (!auth) headers.authorization = "Bearer " + jwt;
  try {
    const upload = path === "voice/transcribe";
    if (upload) headers["content-type"] = req.headers.get("content-type") ?? "";
    const limit = upload ? 970000 : 65536;
    let body: Blob | undefined;
    if (req.body && method !== "GET" && method !== "DELETE") {
      const reader = req.body.getReader();
      const chunks: ArrayBuffer[] = [];
      let bytes = 0;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        bytes += value.byteLength;
        if (bytes > limit) {
          await reader.cancel();
          return fail("INVALID_REQUEST", 413);
        }
        chunks.push(new Uint8Array(value).buffer);
      }
      body = new Blob(chunks);
      if (!upload && (await body.text()).length > 16384)
        return fail("INVALID_REQUEST", 413);
    }
    const upstream = await fetch(
      backend + "/api/" + path + req.nextUrl.search,
      {
        method,
        headers,
        body: body || undefined,
        cache: "no-store",
        redirect: "error",
        signal: req.signal,
      },
    );
    if (!upstream.ok) {
      const e = await upstream.json().catch(() => null);
      return fail(
        /^[A-Z_0-9]{2,60}$/.test(e?.error?.code ?? "")
          ? e.error.code
          : "SERVER_ERROR",
        upstream.status,
      );
    }
    if (auth) {
      const { token } = await upstream.json(),
        data = claims(token);
      if (!data) return fail("INVALID_TOKEN", 502);
      const out = NextResponse.json({ ok: true });
      out.cookies.set(session, token, {
        httpOnly: true,
        secure: origin.startsWith("https:"),
        sameSite: "lax",
        path: "/",
        expires: new Date(data.exp * 1000),
      });
      return out;
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type":
          upstream.headers.get("content-type") ?? "application/json",
        "Server-Timing": upstream.headers.get("Server-Timing") ?? "",
        "Cache-Control": "private, no-store, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return fail("UNAVAILABLE", 503);
  }
}
export { route as GET, route as POST, route as PUT, route as DELETE };
