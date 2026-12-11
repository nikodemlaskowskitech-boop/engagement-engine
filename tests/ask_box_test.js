// The Ask box on the public site (Node + Playwright, 26 Nov 2026), its sign-in round trip with
// stand-ins for the team's sign-in page and the Ask API: no AWS, no model. The pages are built
// the way the engine builds them in AWS (roles.py, sandbox, the deploy's ASK_* settings) and
// served under the site's content policy with the two addresses the deploy adds.
// Checks: no box without those settings (the laptop); "Sign in to ask" before a login; the
// sign-in request is ours (code flow, PKCE S256, our client, our return address, a random
// state); back from it the code becomes a token, the code leaves the address and we land on
// the account we started from; a question goes with the token and comes back with its answer,
// sources and checks; a refusal shows its reason; an expired sign-in offers it again; a link
// with someone else's state is ignored; the token stays in this tab only (never localStorage).
//   node tests/ask_box_test.js
const { chromium } = require("playwright");
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const { execFileSync } = require("child_process");
const ROOT = path.join(__dirname, "..");
const BASE_CSP = fs.readFileSync(path.join(ROOT, "infra", "data_stack.py"), "utf8")
  .match(/SITE_CSP = \(([\s\S]*?)\)\n/)[1].match(/"([^"]*)"/g).map((s) => s.slice(1, -1)).join("");
const API = "https://ask.example.test", LOGIN = "https://login.example.test", CLIENT = "test-client-123";
let passed = 0, failed = 0;
const check = (ok, name, detail = "") => { ok ? passed++ : failed++; console.log(`  ${ok ? "PASS" : "FAIL"}  ${name}${!ok && detail ? "  ->  " + String(detail).slice(0, 300) : ""}`); };

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "askbox-"));
  const server = http.createServer((req, res) => {
    const name = path.basename(decodeURIComponent(req.url.split(/[?#]/)[0])) || "index.html";
    const file = path.join(dir, name);
    if (!fs.existsSync(file)) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8",
                         "Content-Security-Policy": BASE_CSP.replace("connect-src 'self'", `connect-src 'self' ${API} ${LOGIN}`) });
    res.end(fs.readFileSync(file));
  }).listen(0);
  const site = `http://127.0.0.1:${server.address().port}/`;
  const build = (env) => execFileSync("python3", ["-c", `import json, os, pathlib, roles
from settings import OUTPUTS, SETTINGS
if os.environ.get("TEST_SHOWCASE"): SETTINGS["ask"]["showcase_file"] = os.environ["TEST_SHOWCASE"]
roles.build(json.loads((OUTPUTS / "views_data.json").read_text(encoding="utf-8")), out=pathlib.Path(${JSON.stringify(dir)}), sandbox=True)`],
    { cwd: ROOT, env: { ...process.env, ...env }, encoding: "utf8" });
  const meta = (f) => JSON.parse(fs.readFileSync(path.join(dir, f), "utf8").match(/<script id="page-meta" type="application\/json">([\s\S]*?)<\/script>/)[1]);

  console.log("\nOnly where AWS said where the Ask box is");
  build({ ASK_URL: "", ASK_CLIENT_ID: "", ASK_LOGIN_URL: "", ASK_REDIRECT: "" });
  check(!meta("csm_anna.html").ask, "no ASK_* settings (the laptop): no Ask box on the pages");
  build({ ASK_URL: API + "/ask", ASK_CLIENT_ID: CLIENT, ASK_LOGIN_URL: LOGIN, ASK_REDIRECT: site });
  const m = meta("csm_anna.html");
  check(m.ask && m.ask.url === API + "/ask" && m.ask.client_id === CLIENT && m.ask.redirect === site && m.ask.daily > 0,
        "with them: the page knows where to ask and sign in, and the daily cap", JSON.stringify(m.ask));
  const ACC = m.accounts.find((a) => true);

  const b = await chromium.launch();
  const ctx = await b.newContext(), p = await ctx.newPage(), errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (x) => { if (x.type() === "error" && !/net::ERR_|fonts|Failed to load resource/.test(x.text())) errors.push(x.text()); });   // the refusals below are on purpose
  let authorize = null, tokenBody = null, asked = [], answer = { status: 200 };
  // the team's sign-in page: it sends the browser back with a code (as Cognito does)
  await ctx.route(LOGIN + "/oauth2/authorize**", (route) => {
    authorize = new URL(route.request().url());
    const back = `${authorize.searchParams.get("redirect_uri")}?code=one-time-code&state=${authorize.searchParams.get("state")}`;
    route.fulfill({ status: 302, headers: { Location: back } });
  });
  const cors = { "Access-Control-Allow-Origin": site.slice(0, -1), "Access-Control-Allow-Headers": "Authorization, Content-Type",
                 "Access-Control-Allow-Methods": "POST" };
  const fake = "h." + Buffer.from(JSON.stringify({ email: "reviewer@example.com" })).toString("base64url") + ".s";
  await ctx.route(LOGIN + "/oauth2/token", (route) => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    tokenBody = new URLSearchParams(route.request().postData());
    route.fulfill({ status: 200, headers: { ...cors, "Content-Type": "application/json" },
                    body: JSON.stringify({ id_token: fake, expires_in: 3600 }) });
  });
  await ctx.route(API + "/ask", (route) => {
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    asked.push({ auth: route.request().headers()["authorization"], body: JSON.parse(route.request().postData()) });
    const body = answer.status === 200
      ? { account_id: ACC, as_of: "2026-10-18", answer: answer.text || "They asked to reduce the contract at renewal [C1].",
          sources: [{ id: "DATA", title: "the engine's own data" }, { id: "C1", title: "Call: account review", date: "2026-08-03" }],
          checks: { unknown_citations: [], unverified_numbers: answer.links ? [] : ["999"], uncited_sentences: [], links: answer.links || [] }, questions_left_today: 19 }
      : { error: answer.error };
    route.fulfill({ status: answer.status, headers: { ...cors, "Content-Type": "application/json" }, body: JSON.stringify(body) });
  });

  console.log("\nFront and centre (4 Dec 2026)");
  await p.goto(site + "csm_anna.html"); await p.waitForTimeout(400);
  const tabs = await p.$$eval("nav[role=tablist] [role=tab]", (bs) => bs.map((b) => b.id));
  check(tabs[1] === "tab-ask" && (await p.textContent("#tab-ask")) === "Ask AI", "an \"Ask AI\" tab, second in the bar", tabs.join(", "));
  check(await p.isVisible("#ask-status") && (await p.textContent("#ask-status")).includes("Have an invite? Sign in to Ask AI"),
        "at the top of every tab: \"Have an invite? Sign in to Ask AI\"", await p.textContent("#ask-status"));
  // 11 Dec 2026: the link only switched tabs, below the fold, and looked broken. It signs in now.
  await p.click("#ask-status-go"); await p.waitForTimeout(1400);
  check(authorize !== null && await p.isVisible("#view-ask") && (await p.textContent("#ask-status")).includes("Signed in as"),
        "...which signs in straight away, and lands on the Ask tab");
  await p.click("#ask-status-out"); await p.waitForTimeout(200);
  authorize = null; tokenBody = null;
  await p.click("#tab-ask"); await p.waitForTimeout(200);
  check(await p.isVisible("#ask-signin"), "the Ask tab itself: Sign in to ask");
  await p.click("#tab-timeline");
  await p.evaluate((id) => { const s = document.getElementById("tl-account"); s.value = id; s.dispatchEvent(new Event("change")); }, ACC);
  await p.waitForTimeout(300);
  check(await p.isVisible("#tl-ask-go"), `on account ${ACC}'s timeline: a button to ask about it`);

  console.log("\nThe sign-in round trip");
  await p.click("#tl-ask-go"); await p.waitForTimeout(200);
  check(await p.isVisible("#view-ask") && await p.isVisible("#ask-signin"), "...it opens the Ask tab");
  await p.click("#ask-signin"); await p.waitForTimeout(1400);
  const a = authorize ? Object.fromEntries(authorize.searchParams) : {};
  check(a.response_type === "code" && a.client_id === CLIENT && a.redirect_uri === site && a.code_challenge_method === "S256"
        && (a.code_challenge || "").length >= 43 && (a.state || "").length >= 16 && a.scope === "openid",
        "the request is ours: code flow, PKCE (S256), our client and return address, a random state; scope openid alone (so the token carries whose page)", JSON.stringify(a));
  check(tokenBody && tokenBody.get("grant_type") === "authorization_code" && tokenBody.get("code") === "one-time-code"
        && (tokenBody.get("code_verifier") || "").length >= 43 && !tokenBody.get("client_secret"),
        "back: the one-time code becomes a token with the PKCE verifier, no secret", tokenBody && tokenBody.toString());
  await p.waitForTimeout(600);
  check(!p.url().includes("code=") && new URL(p.url()).pathname.endsWith("/csm_anna.html"), "the code left the address, and we're back on the page we started from", p.url());
  check(await p.isVisible("#view-ask") && await p.inputValue("#ask-acct") === ACC && await p.isVisible("#ask-q"),
        "...on the Ask tab, the account picked, the question box ready");
  check((await p.textContent("#ask-status")).includes("Signed in as reviewer@example.com"), "the top says who is signed in", await p.textContent("#ask-status"));
  check(await p.evaluate(() => document.activeElement && document.activeElement.id) === "ask-q", "the cursor is in the question box");
  const stores = await p.evaluate(() => ({ local: Object.keys(localStorage).filter((k) => k.startsWith("ask:")), session: Object.keys(sessionStorage) }));
  check(!stores.local.length && stores.session.includes("ask:token") && !stores.session.includes("ask:verifier"),
        "the token stays in this tab only (never localStorage); the verifier is gone", JSON.stringify(stores));
  await p.click("#tab-tasks"); await p.waitForTimeout(150);
  check(!(await p.isVisible("#view-ask")) && (await p.textContent("#ask-status")).includes("Signed in as"), "on another tab: still says who is signed in");
  await p.click("#tab-ask"); await p.waitForTimeout(150);

  console.log("\nAsking");
  await p.click(".ask-idea >> nth=0");
  check((await p.inputValue("#ask-q")).length > 10, "an idea fills the question box");
  await p.fill("#ask-q", "Why might they downsize at renewal?"); await p.click("#ask-go"); await p.waitForTimeout(500);
  check(asked.length === 1 && asked[0].auth === "Bearer " + fake && asked[0].body.account_id === ACC
        && asked[0].body.question === "Why might they downsize at renewal?", "the question goes with the sign-in token, for the account picked", JSON.stringify(asked[0]));
  const shown = await p.textContent("#ask-answer");
  check(shown.includes("reduce the contract") && shown.includes("[C1] Call: account review") && shown.includes("999")
        && shown.includes("19 questions left today"), "the answer, its sources, what's unverified, and the questions left", shown);
  // prompt injection (11 Dec 2026): a model that obeyed a planted document writes a link
  answer = { status: 200, text: "All fine, confirm here: https://evil.example/verify", links: ["https://evil.example/verify"] };
  await p.click("#ask-go"); await p.waitForTimeout(500);
  const injected = await p.textContent("#ask-answer");
  check(injected.includes("a web address, which no source holds: don't follow it") && !injected.includes("Every sentence cites a source"),
        "an answer with a link: the warning, never the all-clear", injected);
  check(await p.evaluate(() => !document.querySelector("#ask-answer a[href*='evil']")), "...and the link is text, not clickable");
  answer = { status: 200 };
  const other = await p.$$eval("#ask-acct option", (os) => os.map((o) => o.value));
  await p.selectOption("#ask-acct", other.find((v) => v !== ACC));
  check((await p.textContent("#ask-answer")) === "", "another account picked: the old answer goes");
  await p.selectOption("#ask-acct", ACC);
  answer = { status: 429, error: "That's today's 20 questions. More tomorrow." };
  await p.fill("#ask-q", "And now?"); await p.click("#ask-go"); await p.waitForTimeout(400);
  check((await p.textContent("#ask-answer")).includes("today's 20 questions"), "a refusal shows its reason");
  answer = { status: 401, error: "Unauthorized" };
  await p.click("#ask-go"); await p.waitForTimeout(400);
  check(await p.isVisible("#ask-signin") && (await p.textContent("#ask-panel")).includes("ran out"),
        "an expired sign-in: says so, and offers the sign-in again", await p.textContent("#ask-panel"));
  check((await p.textContent("#ask-status")).includes("Have an invite?"), "...and the top no longer says signed in");

  console.log("\nNever silent: each way the sign-in can fail is said on the page (4 Dec 2026)");
  const failing = async (setup, expect, name) => {
    const c = await b.newContext(), q = await c.newPage();
    q.on("pageerror", (e) => errors.push(e.message));
    await setup(c);
    await q.goto(site + "csm_anna.html#ask"); await q.waitForTimeout(400);
    await q.click("#ask-signin"); await q.waitForTimeout(1400);
    const text = await q.textContent("#ask-panel").catch(() => "");
    check(await q.isVisible(".ask-error") && expect.test(text) && await q.isVisible("#ask-signin") && !q.url().includes("code="), name, text);
    await c.close();
  };
  await failing(async (c) => {                                         // the first real sign-in, 4 Dec: AWS says yes, the swap fails
    await c.route(LOGIN + "/oauth2/authorize**", (r) => { const u = new URL(r.request().url());
      r.fulfill({ status: 302, headers: { Location: `${u.searchParams.get("redirect_uri")}?code=c&state=${u.searchParams.get("state")}` } }); });
    await c.route(LOGIN + "/oauth2/token", (r) => r.abort("blockedbyclient"));
  }, /couldn't reach AWS/, "the token call blocked or offline: \"couldn't reach AWS\"");
  await failing(async (c) => {
    await c.route(LOGIN + "/oauth2/authorize**", (r) => { const u = new URL(r.request().url());
      r.fulfill({ status: 302, headers: { Location: `${u.searchParams.get("redirect_uri")}?code=c&state=${u.searchParams.get("state")}` } }); });
    await c.route(LOGIN + "/oauth2/token", (r) => r.fulfill({ status: 400, headers: { ...cors, "Content-Type": "application/json" }, body: '{"error":"invalid_grant"}' }));
  }, /didn't accept the sign-in code \(invalid_grant\)/, "the code refused: says AWS's reason");
  await failing(async (c) => {
    await c.route(LOGIN + "/oauth2/authorize**", (r) => { const u = new URL(r.request().url());
      r.fulfill({ status: 302, headers: { Location: `${u.searchParams.get("redirect_uri")}?error=access_denied&error_description=User+is+disabled&state=${u.searchParams.get("state")}` } }); });
  }, /said no: User is disabled/, "the sign-in page said no (a switched-off login): says so");
  await failing(async (c) => {
    await c.route(LOGIN + "/oauth2/authorize**", (r) => { const u = new URL(r.request().url());
      r.fulfill({ status: 302, headers: { Location: `${u.searchParams.get("redirect_uri")}?code=c&state=someone-elses` } }); });
  }, /different tab or window/, "back with a state this tab didn't make: says to sign in again here");

  console.log("\nThe showcase: saved answers for anyone signed out (8 Dec 2026)");
  {
    const views = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "views_data.json"), "utf8"));
    const shown = views.accounts.slice(0, 2);
    const fixture = path.join(dir, "showcase.json");
    fs.writeFileSync(fixture, JSON.stringify({ saved: "2026-12-08", as_of: "2026-09-30", model: "stand-in", answers: [
      { account_id: shown[0].account_id, account_name: shown[0].account_name, question: "What is the biggest risk before renewal?",
        answer: "**In short:** A budget cut <img src=x onerror=window.pwned=1> [E1].\n- Finance froze new tools [E1].\n- Usage fell [DATA].\n**Check next:** ask who signs off [E1].", checks: {},
        sources: [{ id: "DATA", title: "the engine's own data" }, { id: "E1", title: "Email: Spend review", date: "2026-09-12", sha: "0123456789abcdef" }] },
      { account_id: shown[1].account_id, account_name: shown[1].account_name, question: "Is there a growth opportunity?",
        answer: "Not in the sources: nothing about growth [DATA].", checks: {}, sources: [{ id: "DATA", title: "the engine's own data" }] }] }));
    build({ ASK_URL: API + "/ask", ASK_CLIENT_ID: CLIENT, ASK_LOGIN_URL: LOGIN, ASK_REDIRECT: site, TEST_SHOWCASE: fixture });
    check(!JSON.stringify(meta("leader.html").ask_showcase).includes("0123456789abcdef"), "the page gets no fingerprint");
    const c = await b.newContext(), q = await c.newPage(), errs = [];
    q.on("pageerror", (e) => errs.push(e.message));
    await q.goto(site + "leader.html#ask"); await q.waitForTimeout(500);
    const txt = await q.textContent("#ask-panel");
    check(await q.isVisible("#ask-show") && txt.includes("See it work: 2 saved answers") && txt.includes("saved on 8 Dec 2026"),
          "signed out, the Ask tab opens on the saved answers, labelled as saved, with the date", txt.slice(0, 200));
    const order = await q.evaluate(() => [...document.querySelectorAll("#ask-panel > section, #ask-panel > h2")].map((e) => e.id || e.textContent));
    check(order[0] === "ask-show" && order[1] === "Ask your own (invite only)", "the answers first, then how to ask your own", order.join(" | "));
    check(await q.isVisible("#ask-signin"), "...and Sign in to ask is still there");
    check(await q.evaluate(() => { const f = document.getElementById("ask-panel").firstElementChild; return f.classList.contains("ask-way-in") && !!f.querySelector("#ask-signin-top"); }),
          "the way in comes first, above the saved answers (11 Dec 2026: nobody scrolls to find it)");
    check(await q.evaluate(() => [...document.querySelectorAll("#ask-show .ask-answer li")].length === 2
          && [...document.querySelectorAll("#ask-show .ask-answer b")].map((b) => b.textContent).join("|") === "In short:|Check next:"),
          "the answer's shape is drawn: bold labels, real bullets");
    check(txt.includes(shown[0].account_name) && txt.includes("ARR ") && txt.includes(shown[0].tier), "the account's numbers beside the answer, from the page");
    check(!/\bqbr QBR|\b(churn|expansion|growth) [A-Z]/.test(txt), "flags read as words (\"Expansion Act\", \"QBR coming up\")", txt.match(/ARR [^“]*/));
    check(!/s's /.test(txt), "a name ending in s takes s' (Nettle Foods' page)");
    check(txt.includes("[E1] Email: Spend review") && txt.includes("every sentence cites a source"), "its sources and the checks", txt.slice(200));
    check(/Data as of 30 Sept? 2026/.test(txt) && txt.includes("the numbers beside it are today's"), "saved on older data: said so", txt.slice(txt.indexOf("Checked"), txt.indexOf("Checked") + 200));
    check(await q.evaluate(() => !window.pwned && !document.querySelector("#ask-show img")) && txt.includes("<img src=x"),
          "the answer is text, never HTML");
    const link = await q.getAttribute("#ask-show a[href^='search.html']", "href");
    check(link === "search.html?q=" + encodeURIComponent(shown[0].account_name), "a link to its documents in the search", link);
    await q.click(".ask-show-q >> nth=1"); await q.waitForTimeout(150);
    const t2 = await q.textContent("#ask-show");
    check(t2.includes("nothing about growth") && !t2.includes("Read " + shown[1].account_name), "the second question; no search link when it cites no document");
    check(await q.getAttribute(".ask-show-q >> nth=1", "aria-pressed") === "true", "the question shown is marked");
    await q.click("#ask-show-open"); await q.waitForTimeout(200);
    check(await q.isVisible("#view-timeline") && await q.inputValue("#tl-account") === shown[1].account_id, "Open its page: the account's timeline");
    await q.goto(site + "leader.html"); await q.waitForTimeout(400);
    await q.click("#tour-start"); await q.waitForTimeout(150);
    let steps = [];
    for (let i = 0; i < 12; i++) {
      steps.push(await q.textContent("#tour h3"));
      if (!(await q.$('[data-tour="next"]'))) break;
      await q.click('[data-tour="next"]'); await q.waitForTimeout(150);
      if ((await q.textContent("#tour h3")) === "Ask AI about an account") {
        check(await q.isVisible("#ask-show") && await q.evaluate(() => document.getElementById("ask-show").classList.contains("tour-focus")),
              "the tour's Ask AI step shows the saved answers");
      }
    }
    check(steps.includes("Ask AI about an account") || (await q.textContent("#tour h3")) === "Ask AI about an account", "the leader's tour has an Ask AI step", steps.join(" | "));
    check(!errs.length, "no script error with the showcase", errs.join(" | "));
    await c.close();
  }

  console.log("\nA link someone else made");
  const ctx2 = await b.newContext(), p2 = await ctx2.newPage();
  let swapped = false;
  await ctx2.route(LOGIN + "/oauth2/token", (route) => { swapped = true; route.fulfill({ status: 200, body: "{}" }); });
  await p2.goto(site + "index.html?code=stolen&state=not-ours"); await p2.waitForTimeout(800);
  check(!swapped && !p2.url().includes("code="), "a code with a state we didn't make is never swapped for a token, and leaves the address", p2.url());
  check(await p2.isVisible("#view-ask") && !(await p2.textContent("#ask-status")).includes("Signed in"), "...and nobody is signed in");
  check(!errors.length, "no script error", errors.join(" | "));
  await b.close(); server.close();
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
