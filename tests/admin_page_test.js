// The admin page (admin.py + admin/, 30 Nov 2026), in a real browser (Node + Playwright), with
// stand-ins for the admin's sign-in page and the admin API: no AWS. admin.py serves the page
// the way it does on the laptop (a test config instead of the stack's outputs).
// Checks: only localhost:<port> is answered (DNS rebinding); the content policy lets the page
// call the API and the sign-in page only; "Sign in" before a token; the sign-in request is ours
// (code flow, PKCE S256, our client, our return address, a random state); back from it the code
// becomes a token and leaves the address; the logins, spend and record are drawn as text (a
// note holding HTML stays text); invite, extend, resend and revoke (two clicks) call the API;
// the briefs button starts them; an expired sign-in offers it again; a link with someone else's
// state is ignored; the token stays in this tab only.
//   node tests/admin_page_test.js
const { chromium } = require("playwright");
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");
const ROOT = path.join(__dirname, "..");
const API = "https://admin-api.example.test/admin", LOGIN = "https://admin-login.example.test", CLIENT = "admin-client-9";
let passed = 0, failed = 0;
const check = (ok, name, detail = "") => { ok ? passed++ : failed++; console.log(`  ${ok ? "PASS" : "FAIL"}  ${name}${!ok && detail ? "  ->  " + String(detail).slice(0, 300) : ""}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const get = (port, host) => new Promise((res) => http.get({ host: "127.0.0.1", port, path: "/", headers: { Host: host } },
  (r) => { let b = ""; r.on("data", (c) => (b += c)); r.on("end", () => res({ status: r.statusCode, headers: r.headers, body: b })); })
  .on("error", () => res({ status: 0, headers: {}, body: "" })));          // not up yet

(async () => {
  const port = 18000 + Math.floor(Math.random() * 1000), page = `http://localhost:${port}/`;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "adminpage-"));
  fs.writeFileSync(path.join(dir, "conf.json"), JSON.stringify({ api: API, client_id: CLIENT, login: LOGIN, redirect: page }));
  const server = spawn("python3", ["admin.py", "--no-browser", "--config", path.join(dir, "conf.json"), "--port", String(port)], { cwd: ROOT });
  for (let i = 0; i < 50; i++) { try { if ((await get(port, `localhost:${port}`)).status === 200) break; } catch (e) { /* not up yet */ } await sleep(100); }

  console.log("\nadmin.py: the laptop only");
  const ok = await get(port, `localhost:${port}`);
  const policy = ok.headers["content-security-policy"] || "";
  check(ok.status === 200 && ok.body.includes(CLIENT) && !ok.body.includes("__CONFIG__"), "serves the page with its settings", ok.status);
  check((await get(port, `evil.example:${port}`)).status === 403 && (await get(port, `127.0.0.1:${port}`)).status === 403,
        "any other Host is refused (a domain pointed at 127.0.0.1 can't reach it)");
  const named = await get(port, `admin.cairnpath.test:${port}`);
  check(named.status === 302 && named.headers.location === `http://localhost:${port}/` && !named.body,
        "the friendly name ([admin] page_name) only redirects to localhost, where the sign-in returns", named.status + " " + named.headers.location);
  check((await get(port, `cairnpath.test:${port}`)).status === 403 && (await get(port, `admin.cairnpath.test.evil.example:${port}`)).status === 403,
        "...that exact name only, nothing like it");
  check(policy.includes("connect-src https://admin-api.example.test https://admin-login.example.test;") && policy.includes("script-src 'self'")
        && policy.includes("frame-ancestors 'none'") && !policy.includes("unsafe"), "the page may call the API and the sign-in page only, its own script only", policy);
  check(ok.headers["cache-control"] === "no-store", "never cached");

  // the stand-in API: a few logins, the spend, the record
  let logins = [
    { sub: "11111111-0000-4000-8000-000000000000", email: "ana@example.com", note: "Acme panel <img src=x onerror=window.pwned=1>", person: "leader",
      status: "active", created: "2026-11-20", expires: "2026-12-04", questions_today: 2, questions_month: 7, last_used: "2026-11-30" },
    { sub: "22222222-0000-4000-8000-000000000000", email: "ben@example.com", note: "ex-colleague", person: "csm_1",
      status: "invited", created: "2026-11-29", expires: "2026-12-13", questions_today: 0, questions_month: 0, last_used: null }];
  const calls = [], tokens = [];
  let expire = false, busy = 0, refusedBusy = 0, busyOnce = false;
  const b = await chromium.launch();
  const ctx = await b.newContext(), p = await ctx.newPage(), errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (x) => { if (x.type() === "error" && !/Failed to load resource|401/.test(x.text())) errors.push(x.text()); });
  let authorize = null, tokenBody = null;
  await ctx.route(LOGIN + "/oauth2/authorize**", (route) => {
    authorize = new URL(route.request().url());
    route.fulfill({ status: 302, headers: { Location: `${authorize.searchParams.get("redirect_uri")}?code=one-time&state=${authorize.searchParams.get("state")}` } });
  });
  await ctx.route(LOGIN + "/oauth2/token", (route) => {
    tokenBody = new URLSearchParams(route.request().postData());
    const claims = Buffer.from(JSON.stringify({ email: "nikodem@example.com" })).toString("base64url");
    route.fulfill({ status: 200, contentType: "application/json", headers: { "Access-Control-Allow-Origin": "*" },
                    body: JSON.stringify({ id_token: `h.${claims}.s`, expires_in: 3600 }) });
  });
  await ctx.route(API, (route) => {
    const req = route.request(), cors = { "Access-Control-Allow-Origin": page.slice(0, -1), "Access-Control-Allow-Headers": "Authorization, Content-Type" };
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const body = JSON.parse(req.postData() || "{}");
    // like the real function (one run at a time): a call while another runs is turned away
    if (busy || busyOnce) { busyOnce = false; refusedBusy++; return route.fulfill({ status: 503, contentType: "application/json", headers: cors, body: JSON.stringify({ message: "Service Unavailable" }) }); }
    calls.push(body); tokens.push(req.headers()["authorization"]);
    busy++;
    const send = async (status, j) => { await sleep(80); busy--; return route.fulfill({ status, contentType: "application/json", headers: cors, body: JSON.stringify(j) }); };
    if (expire) return send(401, { message: "Unauthorized" });
    if (body.action === "list") return send(200, { logins, not_made_here: 0, as_of: "2026-11-30", defaults: { person: "leader", days: 14, daily_questions: 20 } });
    if (body.action === "spend") return send(200, { month: "2026-11", features: [{ feature: "ask_account", spent_usd: 1.5, budget_usd: 2 }, { feature: "qbr_brief", spent_usd: 0.1, budget_usd: 1 }] });
    if (body.action === "audit") return send(200, { actions: [{ time: "2026-11-30T09:00:00Z", by: "nikodem@example.com", action: "create", login: "x", email: "ana@example.com", expires: "2026-12-04" }] });
    if (body.action === "create") {
      if (!body.note) return send(400, { error: "Add a note: who it's for and why." });
      const row = { sub: "33333333-0000-4000-8000-000000000000", email: body.email, note: body.note, person: body.person || "leader", status: "invited",
                    created: "2026-11-30", expires: "2026-12-14", questions_today: 0, questions_month: 0, last_used: null };
      logins = [...logins, row]; return send(200, row);
    }
    if (body.action === "revoke") { logins = logins.map((r) => (r.sub === body.sub ? { ...r, status: "revoked" } : r)); return send(200, {}); }
    if (body.action === "briefs") return send(200, { started: true, note: "The engine writes the briefs that changed." });
    return send(200, {});
  });

  console.log("\nSigning in");
  await p.goto(page);
  check(await p.isVisible("#signin-go") && !(await p.isVisible("#app")), "before a sign-in: only the Sign in button, nothing loaded", calls.length);
  check(calls.length === 0, "...and no call to the API");
  await p.click("#signin-go");
  await p.waitForSelector("#app:not([hidden])", { timeout: 5000 }).catch(() => {});
  const a = authorize ? Object.fromEntries(authorize.searchParams) : {};
  check(a.response_type === "code" && a.client_id === CLIENT && a.redirect_uri === page && a.code_challenge_method === "S256"
        && (a.code_challenge || "").length >= 43 && (a.state || "").length >= 16, "the sign-in request: code flow, PKCE S256, our client and address, a random state", JSON.stringify(a));
  check(tokenBody && tokenBody.get("code") === "one-time" && (tokenBody.get("code_verifier") || "").length >= 43 && tokenBody.get("client_id") === CLIENT,
        "the code is swapped for a token with the verifier", tokenBody && tokenBody.toString());
  check(p.url() === page, "the code leaves the address", p.url());
  check((await p.textContent("#who")).includes("nikodem@example.com"), "says who is signed in");
  const stores = await p.evaluate(() => ({ s: sessionStorage.getItem("admin:token"), l: Object.keys(localStorage).length }));
  check(stores.s && stores.l === 0, "the token in this tab only, never localStorage", JSON.stringify(stores));

  console.log("\nWhat it shows");
  await p.waitForSelector("#logins tr"); await p.waitForSelector("#spend tr"); await p.waitForSelector("#audit li");
  const rows = await p.$$eval("#logins tr", (trs) => trs.map((t) => t.innerText));
  check(rows.length === 2 && rows[0].includes("ana@example.com") && rows[0].includes("2 / 7") && rows[1].includes("never"),
        "each login: who, page, status, expiry, questions today / month, last used", rows);
  check(await p.evaluate(() => !window.pwned && !document.querySelector("#logins img")) && rows[0].includes("<img src=x"),
        "a note holding HTML is shown as text, never run");
  check((await p.textContent("#summary")).includes("2 live logins (1 not used yet), 1 asked a question this month"), "the finding first", await p.textContent("#summary"));
  check(await p.isVisible("text=Resend") && (await p.$$("#logins tr:first-child >> text=Resend")).length === 0,
        "Resend only on an invitation never used");
  const spend = await p.textContent("#spend");
  check(spend.includes("$1.50 (75%)") && spend.includes("$2.00") && (await p.getAttribute("#spend tr:first-child td:nth-child(2)", "class")) === "bad",
        "spend against each budget; past 70% marked", spend);
  check((await p.textContent("#audit")).includes("create · ana@example.com · until 2026-12-04 · by nikodem@example.com"), "the record, in words");
  check(tokens.every((t) => t && t.startsWith("Bearer h.")), "every call carries the token");
  check(refusedBusy === 0, "one call at a time: none turned away for running alongside another (30 Nov 2026)", refusedBusy);
  busyOnce = true;
  const before = calls.length;
  await p.click("#logins tr:first-child >> text=Extend"); await sleep(1600);
  check(calls.length > before && !(await p.textContent("#msg")).includes("Unavailable"), "AWS busy once: tried again a second later, no error shown", await p.textContent("#msg"));

  console.log("\nActions");
  await p.fill("#f-email", "cat@example.com"); await p.fill("#f-note", "Globex interview, 2 Dec"); await p.fill("#f-days", "7");
  await p.click("#invite button[type=submit]");
  await p.waitForSelector("text=cat@example.com");
  const made = calls.find((c) => c.action === "create");
  check(made && made.email === "cat@example.com" && made.note === "Globex interview, 2 Dec" && made.days === 7 && !("person" in made),
        "invite: email, note, days; whose page left to the default", JSON.stringify(made));
  check((await p.textContent("#msg")).includes("Invited cat@example.com") && (await p.inputValue("#f-email")) === "", "says what happened and clears the form");
  await p.click("#logins tr:first-child >> text=Extend");
  await sleep(300);
  check(calls.some((c) => c.action === "extend" && c.sub === logins[0].sub), "extend sends that login");
  await p.click("#logins tr:nth-child(2) >> text=Resend"); await sleep(300);
  check(calls.some((c) => c.action === "resend" && c.sub === logins[1].sub), "resend sends that login");
  await p.click("#logins tr:first-child >> text=Revoke"); await sleep(300);
  check(!calls.some((c) => c.action === "revoke") && await p.isVisible("text=Sure? Revoke"), "revoke: the first click only asks");
  await p.click("text=Sure? Revoke"); await sleep(400);
  check(calls.some((c) => c.action === "revoke" && c.sub === logins[0].sub) && (await p.textContent("#msg")).includes("Switched off: ana@example.com"),
        "...the second switches it off and says so");
  await p.click("#briefs"); await sleep(300);
  check(calls.some((c) => c.action === "briefs") && (await p.textContent("#msg")).includes("briefs that changed"), "briefs: started, and says so");
  await p.fill("#f-email", "dan@example.com"); await p.fill("#f-note", " ");
  await p.evaluate(() => document.getElementById("f-note").removeAttribute("required"));
  await p.click("#invite button[type=submit]"); await sleep(300);
  check((await p.textContent("#msg")).includes("Add a note") && (await p.getAttribute("#msg", "class")) === "bad", "a refusal shows its reason");

  console.log("\nSign-in limits");
  expire = true;
  await p.click("#logins tr:last-child >> text=Extend"); await sleep(400);
  check(await p.isVisible("#signin-go") && !(await p.isVisible("#app")) && !(await p.evaluate(() => sessionStorage.getItem("admin:token"))),
        "an expired sign-in: the token dropped, Sign in offered again");
  expire = false;
  const p2 = await ctx.newPage();
  tokenBody = null;
  await p2.goto(page + "?code=stolen&state=not-ours");
  await sleep(500);
  check(!tokenBody && await p2.isVisible("#signin-go") && p2.url() === page, "a link with someone else's code and state: ignored, and the code leaves the address", p2.url());
  check(!errors.length, "no script errors", errors.join(" | "));
  await b.close(); server.kill();
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
