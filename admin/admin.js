// The admin page (30 Nov 2026, the Ask box step 4c). Served by admin.py on the laptop only.
// Sign-in: the code flow with PKCE against the admin's own pool (MFA there), so the page holds
// no secret. The token stays in this tab (sessionStorage) and goes to the admin API only.
// Everything from the API is written as text (textContent), never as HTML: a note typed into
// an invitation can't run as code here.
"use strict";
const CONF = JSON.parse(document.getElementById("conf").textContent);
const $ = (id) => document.getElementById(id);
let DEFAULTS = {}, ARMED = null;          // ARMED: the revoke waiting for its second click

function get(k) { try { return sessionStorage.getItem("admin:" + k); } catch (e) { return null; } }
function set(k, v) { try { if (v == null) sessionStorage.removeItem("admin:" + k); else sessionStorage.setItem("admin:" + k, v); } catch (e) { /* private mode */ } }
function b64url(bytes) { return btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
function token() { const t = get("token"), until = +get("until") || 0; return t && Date.now() < until ? t : null; }
function who() {
  try { return JSON.parse(atob(token().split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).email || "the admin"; }
  catch (e) { return "the admin"; }
}
// a small element with text (never HTML)
function el(tag, text, cls) { const e = document.createElement(tag); if (text != null) e.textContent = String(text); if (cls) e.className = cls; return e; }
function say(text, bad) { const m = $("msg"); m.textContent = text || ""; m.className = bad ? "bad" : "ok"; }

async function signIn() {
  const verifier = b64url(crypto.getRandomValues(new Uint8Array(32)));
  const challenge = b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)));
  const state = b64url(crypto.getRandomValues(new Uint8Array(16)));
  set("verifier", verifier); set("state", state);
  location.assign(CONF.login + "/oauth2/authorize?" + new URLSearchParams({
    response_type: "code", client_id: CONF.client_id, redirect_uri: CONF.redirect, scope: "openid email",
    state, code_challenge: challenge, code_challenge_method: "S256" }));
}
// back from the sign-in page: the code becomes a token, and leaves the address
async function comeBack() {
  const q = new URLSearchParams(location.search), code = q.get("code");
  if (!code) return false;
  if (q.get("state") && q.get("state") === get("state")) {          // our own request, not someone else's link
    try {
      const r = await fetch(CONF.login + "/oauth2/token", { method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ grant_type: "authorization_code", client_id: CONF.client_id, code,
                                    redirect_uri: CONF.redirect, code_verifier: get("verifier") || "" }) });
      const j = await r.json();
      if (j.id_token) { set("token", j.id_token); set("until", String(Date.now() + ((j.expires_in || 3600) - 60) * 1000)); }
    } catch (e) { /* no token: the sign-in is offered again */ }
  }
  set("verifier", null); set("state", null);
  history.replaceState(null, "", location.pathname);               // the code never stays in the address
  return true;
}
function signOut() { set("token", null); set("until", null); draw(); }

// One call at a time (30 Nov 2026): the admin function runs one at a time (it writes the login
// list back whole), so AWS turns away a second call while one runs ("Service Unavailable").
// The page queues its calls, and tries once more after a second if AWS is still busy.
let QUEUE = Promise.resolve();
function call(action, extra) {
  const next = QUEUE.then(() => send(action, extra));
  QUEUE = next.catch(() => null);
  return next;
}
async function send(action, extra) {
  let r = null, j = {};
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      r = await fetch(CONF.api, { method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + token() },
        body: JSON.stringify({ action, ...(extra || {}) }) });
      try { j = await r.json(); } catch (e) { j = {}; }
    } catch (e) { r = null; }
    if (!r || (r.status !== 503 && r.status !== 429)) break;
    await new Promise((res) => setTimeout(res, 1000));        // busy: once more, a second later
  }
  if (r && r.status === 401) { signOut(); return null; }           // the sign-in ran out
  if (!r || !r.ok) { say((j && (j.error || j.message)) || "AWS didn't answer. Try again in a minute.", true); return null; }
  return j;
}

function draw() {
  const signed = !!token();
  $("signin").hidden = signed; $("app").hidden = !signed;
  const w = $("who"); w.textContent = "";
  if (!signed) return;
  w.append("Signed in as " + who() + " · ");
  const out = el("button", "Sign out", "link"); out.addEventListener("click", signOut); w.append(out);
  refresh();
}
async function refresh() { await loadLogins(); await loadSpend(); await loadAudit(); }   // in turn, never at once

async function loadLogins() {
  const j = await call("list");
  if (!j) return;
  DEFAULTS = j.defaults || {};
  if (!$("f-person").value) $("f-person").placeholder = DEFAULTS.person || "leader";
  if (!$("f-days").value) $("f-days").placeholder = String(DEFAULTS.days || 14);
  $("defaults").textContent = `A new login sees ${DEFAULTS.person || "the leader"}'s page for ${DEFAULTS.days} days, ` +
    `${DEFAULTS.daily_questions} questions a day. AWS emails them a temporary password.`;
  const rows = j.logins || [], live = rows.filter((r) => r.status === "active" || r.status === "invited");
  const used = live.filter((r) => r.questions_month > 0).length;
  $("summary").textContent = `${live.length} live login${live.length === 1 ? "" : "s"} (${live.filter((r) => r.status === "invited").length} not used yet), ` +
    `${used} asked a question this month` + (j.not_made_here ? `; ${j.not_made_here} made outside this page` : "") + ` · as of ${j.as_of}`;
  const body = $("logins"); body.textContent = "";
  if (!rows.length) { const tr = el("tr"); const td = el("td", "No demo logins yet: invite someone above.", "note"); td.colSpan = 8; tr.append(td); body.append(tr); }
  for (const r of rows) {
    const tr = el("tr");
    tr.append(el("td", r.email), el("td", r.note), el("td", r.person));
    const st = el("td"); st.append(el("span", r.status, "st " + r.status)); tr.append(st);
    tr.append(el("td", r.expires), el("td", `${r.questions_today} / ${r.questions_month}`), el("td", r.last_used || "never"));
    const acts = el("td", null, "actions");
    if (r.status !== "revoked") acts.append(button("Extend", () => act("extend", r, `Extended: ${r.email}`)));
    if (r.status === "invited") acts.append(button("Resend", () => act("resend", r, `Invitation sent again to ${r.email}`)));
    if (r.status === "active" || r.status === "invited") {
      const b = button(ARMED === r.sub ? "Sure? Revoke" : "Revoke", () => {
        if (ARMED !== r.sub) { ARMED = r.sub; loadLogins(); return; }  // a second click, so one slip can't revoke
        ARMED = null; act("revoke", r, `Switched off: ${r.email}. Refused from their next question.`);
      });
      b.className = "warn"; acts.append(b);
    }
    tr.append(acts); body.append(tr);
  }
}
function button(text, fn) { const b = el("button", text); b.type = "button"; b.addEventListener("click", fn); return b; }
async function act(action, r, done) {
  const j = await call(action, { sub: r.sub });
  if (j) { say(done); refresh(); }
}

async function loadSpend() {
  const j = await call("spend");
  if (!j) return;
  const body = $("spend"); body.textContent = "";
  for (const f of j.features || []) {
    const tr = el("tr");
    const share = f.budget_usd ? Math.round(100 * f.spent_usd / f.budget_usd) : 0;
    tr.append(el("td", f.feature), el("td", `$${f.spent_usd.toFixed(2)} (${share}%)`, share >= 70 ? "bad" : ""), el("td", `$${f.budget_usd.toFixed(2)}`));
    body.append(tr);
  }
}
async function loadAudit() {
  const j = await call("audit");
  if (!j) return;
  const list = $("audit"); list.textContent = "";
  for (const a of j.actions || []) {
    const bits = [a.time.replace("T", " ").replace("Z", " UTC"), a.action, a.email || a.login || "", a.expires ? "until " + a.expires : "", "by " + a.by];
    list.append(el("li", bits.filter(Boolean).join(" · ")));
  }
  if (!(j.actions || []).length) list.append(el("li", "Nothing yet."));
}

$("signin-go").addEventListener("click", signIn);
$("invite").addEventListener("submit", async (e) => {
  e.preventDefault();
  const extra = { email: $("f-email").value.trim(), note: $("f-note").value.trim() };
  if ($("f-person").value.trim()) extra.person = $("f-person").value.trim();
  if ($("f-days").value) extra.days = +$("f-days").value;
  const j = await call("create", extra);
  if (j) { say(`Invited ${j.email}: ${j.person}'s page until ${j.expires}. AWS has emailed them a temporary password.`); $("invite").reset(); refresh(); }
});
$("briefs").addEventListener("click", async () => {
  $("briefs").disabled = true;
  const j = await call("briefs");
  $("briefs").disabled = false;
  if (j) { say(j.note || "Started."); loadAudit(); }
});
comeBack().then(draw);
