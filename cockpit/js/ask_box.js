  // ---------------------------------------------------------------- the Ask box (26 Nov 2026; its own tab, 4 Dec 2026)
  // The public site only (PAGE.ask: AWS told the engine where it is). A CS login signs in on the
  // team's own sign-in page, asks one question about the account open here, and gets an answer
  // from the engine's facts and the account's redacted documents, every sentence with its
  // source, checked. Sign-in: the code flow with PKCE, so the page holds no secret. The token
  // stays in this tab (sessionStorage, gone when the tab closes) and goes to the Ask API only.
  // Nothing typed here is kept, here or there: the function stores counts, never text.
  // Function declarations only, above the first draw: the account page draws before this part
  // of the script has run, and a const here wouldn't exist yet ("before initialization").
  function askConf() { return (PAGE && PAGE.ask) || null; }
  function askGet(k) { try { return sessionStorage.getItem("ask:" + k); } catch (e) { return null; } }
  function askSet(k, v) { try { if (v == null) sessionStorage.removeItem("ask:" + k); else sessionStorage.setItem("ask:" + k, v); } catch (e) { /* private mode */ } }
  function b64url(bytes) { return btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
  function askToken() {
    const t = askGet("token"), until = +askGet("until") || 0;
    return t && Date.now() < until ? t : null;
  }
  function askWho() {
    try { const p = JSON.parse(atob(askToken().split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))); return p.email || "a CS login"; }
    catch (e) { return "a CS login"; }
  }
  // the accounts on this page, by name, for the Ask tab's picker
  function askAccounts() { return Object.values(byId).slice().sort((a, b) => a.account_name.localeCompare(b.account_name)); }
  // to the team's sign-in page; it comes back to the site's address with a one-time code
  async function askSignIn(id) {
    const ASK = askConf();
    askSet("error", null);
    try {
      const verifier = b64url(crypto.getRandomValues(new Uint8Array(32)));
      const challenge = b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)));
      const state = b64url(crypto.getRandomValues(new Uint8Array(16)));
      askSet("verifier", verifier); askSet("state", state);
      askSet("back", (location.pathname.split("/").pop() || "index.html") + "|" + (id || ""));
      location.assign(ASK.login + "/oauth2/authorize?" + new URLSearchParams({
        // "openid" alone: the ID token then carries every attribute the client may read, whose page
        // (custom:person) included; "openid email" would limit it to the email (4 Dec 2026)
        response_type: "code", client_id: ASK.client_id, redirect_uri: ASK.redirect, scope: "openid",
        state, code_challenge: challenge, code_challenge_method: "S256" }));
    } catch (e) {
      askSet("error", "This browser couldn't start the sign-in (" + (e && e.name || "error") + "). Try another browser.");
      drawAskPanel();
    }
  }
  // back from the sign-in page: the code becomes a token, then the Ask tab on the account picked.
  // Never silent (4 Dec 2026, the first real sign-in: AWS said yes, the page showed nothing and
  // the box offered the sign-in again). Whatever stops it is written on the Ask tab, in words.
  async function askReturn() {
    const ASK = askConf();
    const q = new URLSearchParams(location.search), code = q.get("code"), err = q.get("error");
    if (!ASK || (!code && !err)) return false;
    const [page, id] = (askGet("back") || "").split("|");
    let problem = null;
    if (err) problem = "The sign-in page said no: " + String(q.get("error_description") || err).slice(0, 200) + ".";
    else if (!q.get("state") || q.get("state") !== askGet("state") || !askGet("verifier"))
      problem = "The sign-in came back to a different tab or window than the one it started in, so this page can't finish it. Click Sign in again, in this tab.";
    else {
      try {
        const r = await fetch(ASK.login + "/oauth2/token", { method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: new URLSearchParams({ grant_type: "authorization_code", client_id: ASK.client_id, code,
                                      redirect_uri: ASK.redirect, code_verifier: askGet("verifier") || "" }) });
        let j = {};
        try { j = await r.json(); } catch (e) { j = {}; }
        if (r.ok && j.id_token) { askSet("token", j.id_token); askSet("until", String(Date.now() + ((j.expires_in || 3600) - 60) * 1000)); }
        else problem = "AWS didn't accept the sign-in code (" + String(j.error || "HTTP " + r.status).slice(0, 80) + "). Click Sign in again.";
      } catch (e) {
        problem = "The page couldn't reach AWS to finish the sign-in: the browser blocked the call, or you're offline. Try again; if it keeps happening, tell the admin.";
      }
    }
    askSet("error", problem);
    askSet("verifier", null); askSet("state", null); askSet("back", null);
    askSet("land", id || "-");                                         // land on the Ask tab, on that account
    location.replace(page && /^[\w.-]+\.html$/.test(page) ? page : location.pathname);   // the code never stays in the address
    return true;
  }
  function askSignOut() {
    askSet("token", null); askSet("until", null);
    askStatus(); drawAskPanel();
  }
  // who is signed in, at the top of every tab; signed out, the way in
  function askStatus() {
    const host = $("ask-status");
    if (!host) return;
    if (!askConf()) { host.hidden = true; return; }
    host.hidden = false;
    if (askToken()) {
      host.innerHTML = `Signed in as <b title="${esc(askWho())}">${esc(askWho())}</b> · <button type="button" class="linkish" id="ask-status-out">Sign out</button>`;
      $("ask-status-out").addEventListener("click", askSignOut);
    } else {
      // 11 Dec 2026: "Ask AI" here only switched tabs, below the fold: it looked broken. Someone
      // with an invite wants to sign in, so the link signs in (back on the Ask tab afterwards).
      host.innerHTML = `Have an invite? <button type="button" class="linkish" id="ask-status-go">Sign in to Ask AI</button>`;
      $("ask-status-go").addEventListener("click", () => askSignIn(askGet("acct") || ""));
    }
  }
  // the Ask tab, on an account if one is given
  function askOpen(id) {
    if (id && byId[id]) askSet("acct", id);
    $("tl-back").hidden = true;
    show("ask"); drawAskPanel();
    $("view-ask").scrollIntoView({ block: "start" });     // the tab's content, not the top of the page
  }
  function drawAskPanel() {
    const ASK = askConf(), host = $("ask-panel");
    if (!host || !ASK) return;
    const err = askGet("error");
    let x = err ? `<p class="ask-error" role="alert"><b>The sign-in didn't finish.</b> ${esc(err)}</p>` : "";
    if (!askToken()) {
      const SHOW = askShowcase();
      x += (SHOW ? `<h2>Ask your own (invite only)</h2>` : `<h2>Invite only</h2>`) +
        `<p>For invited reviewers and the CS team: the admin makes each login, and a login sees one person's page. ${ASK.daily} questions a day each. Nothing you type is kept.</p>` +
        `<p><button class="small primary" id="ask-signin">Sign in to ask</button></p>` +
        `<p class="note">Your invitation email has your username and a temporary password; the first sign-in asks you to choose your own.</p>`;
      // the way in first, one line, so nobody has to scroll past the saved answers to find it
      const top = SHOW ? `<p class="ask-way-in">Have an invite? <button class="small primary" id="ask-signin-top">Sign in to ask your own</button> <span class="note">or read ${plural(SHOW.answers.length, "saved answer")} below.</span></p>` : "";
      host.innerHTML = top + (SHOW ? `<section id="ask-show" class="ask-show"></section>` : "") + x;
      if (SHOW) $("ask-signin-top").addEventListener("click", () => askSignIn(askGet("acct") || ""));
      $("ask-signin").addEventListener("click", () => askSignIn(askGet("acct") || ""));
      if (SHOW) drawShowcase(0);
      return;
    }
    // accounts with tickets, emails or calls first (an answer from facts alone is thin), each group by name
    const R = D.research || {}, accs = askAccounts(), docs = accs.filter((a) => R[a.account_id]), rest = accs.filter((a) => !R[a.account_id]);
    const cur = byId[askGet("acct")] ? askGet("acct") : ((docs[0] || accs[0]) || {}).account_id;
    const opt = (a) => `<option value="${esc(a.account_id)}"${a.account_id === cur ? " selected" : ""}>${esc(a.account_name)} (${esc(a.tier)})</option>`;
    const ideas = ["What is the biggest risk before renewal?", "What have they complained about most?", "Is there a growth opportunity?"];
    x += `<div class="ask-pick"><label>Account <select id="ask-acct">` +
      (docs.length ? `<optgroup label="With tickets, emails or calls (${docs.length})">${docs.map(opt).join("")}</optgroup>` : "") +
      (rest.length ? `<optgroup label="Facts only (${rest.length})">${rest.map(opt).join("")}</optgroup>` : "") +
      `</select></label></div>` +
      `<div class="fc-form"><input id="ask-q" type="text" maxlength="${ASK.max_chars}" placeholder="e.g. Why might they downsize at renewal?" aria-label="Your question">` +
      `<button class="small primary" id="ask-go">Ask</button></div>` +
      `<div class="chips" aria-label="Ideas">` + ideas.map((t) => `<button type="button" class="small ask-idea">${esc(t)}</button>`).join("") + `</div>` +
      `<div id="ask-answer" role="status"></div>` +
      `<p class="note">Signed in as ${esc(askWho())} · <button class="link" id="ask-out">Sign out</button>. People in the documents are labels (Customer A, CS 1): nothing can turn them back. Check a source before acting on it.</p>`;
    host.innerHTML = x;
    const pick = $("ask-acct");
    pick.addEventListener("change", () => { askSet("acct", pick.value); $("ask-answer").innerHTML = ""; });
    if (cur) askSet("acct", cur);
    host.querySelectorAll(".ask-idea").forEach((b) => b.addEventListener("click", () => { $("ask-q").value = b.textContent; $("ask-q").focus(); }));
    $("ask-go").addEventListener("click", () => askNow(pick.value));
    $("ask-q").addEventListener("keydown", (e) => { if (e.key === "Enter") askNow(pick.value); });
    $("ask-out").addEventListener("click", askSignOut);
  }
  // The showcase (8 Dec 2026, Nikodem: "a feature presentation" for every visitor): three real
  // answers saved by ask_showcase.py, through the same steps as a live question, shown to anyone
  // signed out. Labelled as saved, with the date; the account's numbers beside each are the page's
  // own, today's. Text only through esc(): an answer is the model's words.
  // An answer's shape (11 Dec 2026, Nikodem: "findings put together rather than actionable
  // structured findings"): ask.py asks for "**In short:**" and the other bold labels, and "- "
  // bullets. Escaped first, then only those two marks become HTML: the model's words stay text.
  function askFormat(text) {
    const html = [], items = [];
    const flush = () => { if (items.length) html.push(`<ul>${items.splice(0).map((i) => `<li>${i}</li>`).join("")}</ul>`); };
    for (const raw of String(text || "").split(/\n+/)) {
      const line = esc(raw.trim()).replace(/^\*\*([^*]{1,120}?:)\*\*/, "<b>$1</b>");
      if (!line) continue;
      if (/^[-•] /.test(line)) { items.push(line.slice(2)); continue; }
      flush(); html.push(`<p>${line}</p>`);
    }
    flush();
    return html.join("");
  }
  function askShowcase() {
    const S = PAGE && PAGE.ask_showcase;
    return S && (S.answers || []).length ? S : null;
  }
  function drawShowcase(i) {
    const S = askShowcase(), host = $("ask-show");
    if (!S || !host) return;
    const a = S.answers[i], acc = byId[a.account_id];
    // "Expansion Act", "Churn Shelfware", "QBR coming up" (the status already names the QBR)
    const flags = acc ? acc.flags.filter((f) => ["churn", "expansion", "growth", "qbr"].includes(f.flag))
      .map((f) => f.flag === "qbr" ? f.status : f.flag[0].toUpperCase() + f.flag.slice(1) + " " + f.status) : [];
    const own = (n) => esc(n) + (/s$/i.test(n) ? "'" : "'s");       // Nettle Foods', Juniper Software's
    const facts = acc ? [acc.tier, "ARR " + money(acc.arr), ...flags].join(" · ") : "";
    const docs = a.sources.filter((s) => s.id !== "DATA");
    host.innerHTML = `<h2>See it work: ${plural(S.answers.length, "saved answer")}</h2>` +
      `<p>Real answers from Ask AI, saved on ${fmtFull(S.saved)}. The same steps as a live question: the account's numbers and its own tickets, emails and call notes, people's names removed before the model reads them, every sentence with its source, then checked.</p>` +
      `<div class="chips" role="group" aria-label="Saved questions">` +
      S.answers.map((x, k) => `<button type="button" class="small ask-show-q" data-k="${k}" aria-pressed="${k === i}">${esc(x.account_name)}: ${esc(x.question)}</button>`).join("") + `</div>` +
      `<p class="ask-show-head"><b>${esc(a.account_name)}</b>${facts ? ` <span class="note">${esc(facts)}</span>` : ""}<br>“${esc(a.question)}”</p>` +
      `<div class="ask-answer">${askFormat(a.answer)}</div>` +
      `<p class="note"><b>Sources:</b> ` + a.sources.map((s) => `[${esc(s.id)}] ${esc(s.title)}${s.date ? ` (${fmtFull(s.date)})` : ""}`).join(" · ") + `</p>` +
      `<p class="note">Checked when saved: every sentence cites a source; every number traces back to one. Data as of ${fmtFull(S.as_of)}` +
      (S.as_of !== D.as_of ? `; the numbers beside it are today's (${fmtFull(D.as_of)}).` : ".") + `</p>` +
      `<p class="note">` + (docs.length ? `<a href="search.html?q=${encodeURIComponent(a.account_name)}">Read ${own(a.account_name)} documents in the search</a>` : "") +
      (acc ? `${docs.length ? " · " : ""}<button type="button" class="linkish" id="ask-show-open">Open ${own(a.account_name)} page</button>` : "") + `</p>`;
    host.querySelectorAll(".ask-show-q").forEach((b) => b.addEventListener("click", () => drawShowcase(+b.dataset.k)));
    if (acc) $("ask-show-open").addEventListener("click", () => openAccount(a.account_id));
  }
  // on an account's timeline: one line, and the way to the Ask tab on that account
  function drawAsk(id) {
    const ASK = askConf();
    const host = $("tl-ask");
    if (!host) return;
    if (!ASK || !id || !byId[id]) { host.hidden = true; host.innerHTML = ""; return; }
    host.hidden = false;
    host.innerHTML = `<h2>Ask AI about this account</h2>` +
      `<p class="finding small">One question about ${esc(byId[id].account_name)}, answered from the engine's facts and its own tickets, emails and call notes, every sentence with its source.</p>` +
      `<p><button class="small primary" id="tl-ask-go">Ask AI about ${esc(byId[id].account_name)}</button></p>`;
    $("tl-ask-go").addEventListener("click", () => askOpen(id));
  }
  async function askNow(id) {
    const ASK = askConf();
    const q = ($("ask-q").value || "").trim(), out = $("ask-answer"), go = $("ask-go");
    if (!q) return;
    go.disabled = true; out.innerHTML = `<p class="note">Asking… about ten seconds.</p>`;
    let r = null, j = {};
    try {
      r = await fetch(ASK.url, { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + askToken() },
                                 body: JSON.stringify({ account_id: id, question: q }) });
      try { j = await r.json(); } catch (e) { j = {}; }
    } catch (e) { r = null; }
    go.disabled = false;
    if (r && r.status === 401) { askSet("error", "Your sign-in ran out (it lasts an hour). Sign in again to keep asking."); askSignOut(); return; }
    if (!r || !r.ok) {
      out.innerHTML = `<p class="note bad">${esc((j && (j.error || j.message)) || "No answer this time. Try again in a minute.")}</p>`;
      return;
    }
    const c = j.checks || {}, issues = [
      ...(c.unknown_citations || []).length ? [`citations to sources that don't exist: ${c.unknown_citations.join(", ")}`] : [],
      ...(c.unverified_numbers || []).length ? [`numbers found in no source: ${c.unverified_numbers.join(", ")}`] : [],
      ...(c.uncited_sentences || []).length ? [`${plural(c.uncited_sentences.length, "sentence")} without a source`] : [],
      ...(c.label_mixups || []).length ? [`a person's label used for the account`] : [],
      ...(c.links || []).length ? [`a web address, which no source holds: don't follow it`] : []];   // prompt injection (11 Dec 2026)
    out.innerHTML = `<div class="ask-answer">${askFormat(j.answer)}</div>` +
      `<p class="note"><b>Sources:</b> ` + (j.sources || []).map((s) => `[${esc(s.id)}] ${esc(s.title)}${s.date ? ` (${fmtFull(s.date)})` : ""}`).join(" · ") + `</p>` +
      (issues.length ? `<p class="note bad"><b>Unverified, check before relying on it:</b> ${esc(issues.join("; "))}.</p>`
                     : `<p class="note">Every sentence cites a source; every number traces back to one.</p>`) +
      `<p class="note">Data as of ${fmtFull(j.as_of)}. ${plural(j.questions_left_today, "question")} left today.</p>`;
  }
  // on load: back from the sign-in page (it reloads), or landing on the Ask tab after it
  if (askConf()) {
    $("tab-ask").addEventListener("click", drawAskPanel);
    askReturn().then((left) => {
      if (left) return;
      askStatus();
      const land = askGet("land");
      if (land) {
        askSet("land", null);
        askOpen(land !== "-" ? land : null);
        const q = $("ask-q"); if (q) q.focus();
      } else if (current === "ask") drawAskPanel();                   // a link straight to it: #ask
    });
  } else {                                                           // the laptop: no Ask tab at all
    for (const k of ["tab-ask", "view-ask"]) { const n = $(k); if (n) n.remove(); }
  }
