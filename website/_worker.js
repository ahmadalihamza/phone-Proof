// Only the website uses this gateway. Android still connects directly to the API.
const backend = "https://http--phoneproof-api--2lsx9bz6l89b.code.run";
const site = "https://phoneoof.site";
const pages = new Set(["/pricing", "/support", "/privacy", "/terms", "/delete-account",
  "/ready", "/user", "/account", "/shop", "/admin", "/payments/return"]);

function error(status, detail) {
  return Response.json({ detail }, { status, headers: { "Cache-Control": "no-store" } });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const read = request.method === "GET" || request.method === "HEAD";
    // A single canonical login origin prevents sessions splitting between www and apex.
    if (url.origin !== site) {
      if (!read) return error(403, "Use phoneoof.site");
      return Response.redirect(site + url.pathname + url.search, 308);
    }
    if (url.pathname === "/download" || url.pathname === "/download/") {
      return Response.redirect(site + "/#download", 302);
    }
    const path = url.pathname.replace(/\/$/, "");
    if (read && pages.has(path) && path !== url.pathname) {
      return Response.redirect(site + path + url.search, 308);
    }
    const api = path.startsWith("/api/v1/") || path.startsWith("/web/auth/");
    const asset = path.startsWith("/portal-assets/");
    if (!api && !asset && !pages.has(path) && !path.startsWith("/r/")) {
      return env.ASSETS.fetch(request);
    }
    if (!read && (!api || request.method !== "POST")) return error(405, "Method unavailable");
    const headers = new Headers();
    const webhook = url.pathname === "/api/v1/payments/webhooks/creem_live";
    if (webhook && !read) {
      // Preserve Creem's exact body. Never forward a browser session or trust
      // this event as proof of settlement. FastAPI authenticates the HMAC.
      const signature = request.headers.get("creem-signature") || "";
      if (!/^[0-9a-f]{64}$/.test(signature)) return error(401, "Invalid webhook signature");
      headers.set("creem-signature", signature);
    } else if (!read) {
      // Validate the browser origin BEFORE translating to FastAPI's pinned origin.
      if (request.headers.get("Origin") !== site ||
          request.headers.get("X-PhoneProof-Request") !== "dashboard") {
        return error(403, "Same-origin dashboard request required");
      }
      headers.set("Origin", backend);
      headers.set("X-PhoneProof-Request", "dashboard");
    }
    for (const key of ["Accept", "Content-Type", "Accept-Language"]) {
      if (request.headers.has(key)) headers.set(key, request.headers.get(key));
    }
    const session = request.headers.get("Cookie")?.match(/(?:^|;\s*)(pp_web=[^;]+)/);
    if (api && !webhook && session) headers.set("Cookie", session[1]);
    const target = new URL(backend);
    target.pathname = path;
    target.search = url.search;
    try {
      const upstream = await fetch(target, {
        method: request.method, headers, redirect: "manual",
        body: read ? undefined : request.body,
        cf: { cacheEverything: false }
      });
      const response = new Response(upstream.body, upstream);
      // Google Identity Services needs the login site's origin. Never send the
      // dashboard path or query to Google, or change private report responses.
      if (read && ["/user", "/account", "/shop"].includes(path)) {
        response.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
      }
      if (!asset) response.headers.set("Cache-Control", "private, no-store");
      if (!path.startsWith("/web/auth/")) response.headers.delete("Set-Cookie");
      if (response.headers.has("Location")) {
        const next = new URL(response.headers.get("Location"), target);
        if (next.origin !== backend && next.origin !== site) return error(502, "Unexpected redirect");
        response.headers.set("Location", site + next.pathname + next.search + next.hash);
      }
      return response;
    } catch {
      return error(502, "PhoneProof is temporarily unavailable. Please retry.");
    }
  }
};
