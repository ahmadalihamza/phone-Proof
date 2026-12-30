import assert from "node:assert/strict";
import gateway from "../website/_worker.js";

const site = "https://phoneoof.site";
const api = "https://http--phoneproof-api--2lsx9bz6l89b.code.run";
const env = { ASSETS: { fetch: req => new Response(new URL(req.url).pathname) } };
const get = (path, options) => gateway.fetch(new Request(site + path, options), env);
const original = globalThis.fetch;
let forwarded;
try {
  globalThis.fetch = async (u, opts) => {
    forwarded = new Request(u, { ...opts, duplex: "half" });
    return new Response("ok", { headers: { "Set-Cookie": "pp_web=fixture; HttpOnly; Secure; SameSite=Strict" } });
  };
  const headers = { Origin: site, "X-PhoneProof-Request": "dashboard",
    Cookie: "other=private; pp_web=fixture", "Content-Type": "application/json" };
  const post = h => get("/web/auth/logout", {method:"POST", headers:h, body:"{}"});
  assert.equal((await post({...headers, Origin:"https://other.example"})).status,403);
  assert.equal((await post({Origin:site})).status,403);
  assert.equal(forwarded,undefined);
  const hook="/api/v1/payments/webhooks/creem_live";
  const raw="  {  }\n";
  assert.equal((await get(hook,{method:"POST",body:raw})).status,401);
  await get(hook,{method:"POST",body:raw,headers:{"creem-signature":"b".repeat(64),Cookie:"pp_web=fixture"}});
  assert.equal(await forwarded.text(),raw);
  assert.equal(forwarded.headers.get("creem-signature"),"b".repeat(64));
  assert.equal(forwarded.headers.get("cookie"),null);
  assert.equal((await get("/api/v1/payments/webhooks/creem",{method:"POST"})).status,403);
  await get("/ready");
  assert.equal(forwarded.url,api+"/ready");
  const response = await post(headers);
  assert.match(response.headers.get("Set-Cookie"),/HttpOnly/);
  assert.match(response.headers.get("Cache-Control"),/no-store/);
  assert.equal(forwarded.headers.get("Cookie"),"pp_web=fixture");
  assert.equal(forwarded.headers.get("Origin"),api);
  assert.equal(await forwarded.text(),"{}");
  assert.equal((await get("/user/")).headers.get("Location"),site+"/user");
  for (const path of ["/user", "/account", "/shop"]) {
    assert.equal((await get(path)).headers.get("Referrer-Policy"),"strict-origin-when-cross-origin");
  }
  for (const path of ["/admin", "/r/private", "/api/v1/auth/capabilities"]) {
    assert.equal((await get(path)).headers.get("Referrer-Policy"),null);
  }
  assert.equal(await (await get("/apk/1.0.1/0.bin")).text(),"/apk/1.0.1/0.bin");
  assert.equal((await get("/api/v1/auth/me",{headers})).headers.has("Set-Cookie"),false);
  globalThis.fetch = async () => Response.redirect("https://other.example/");
  assert.equal((await get("/user")).status,502);
} finally { globalThis.fetch = original; }
console.log("PASS origin, session, redirect and static routing");
if (process.argv.includes("--live-read")) {
  for (const path of ["pricing","support","privacy","terms","delete-account","user","shop","admin"]) {
    const page = await get("/"+path);
    assert.equal(page.status,200,path);
    const html = await page.text();
    assert.match(html,/PhoneProof/);
    assert.doesNotMatch(html,/code\.run/);
    assert.ok(!page.headers.has("Location"));
    console.log(path,html.match(/<title>(.*?)<\/title>/)?.[1]);
  }
}
