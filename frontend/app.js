/* Claude Architect Prep — single-page app (no build step).
 * All data comes from the FastAPI backend under /api. The browser never holds an Anthropic key. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const app = $("#app");
const state = { user: null, token: localStorage.getItem("token"), blueprint: null, timers: [] };
const DOMAIN_SHORT = { 1: "Agentic", 2: "Tools & MCP", 3: "Claude Code", 4: "Prompts & Output", 5: "Context & Reliability" };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 2800);
}
function pct(x) { return x == null ? "—" : Math.round(x * 100) + "%"; }
function bar(p) { return `<div class="progress" aria-label="${p}%"><span style="width:${Math.max(0, Math.min(100, p))}%"></span></div>`; }
function clearTimers() { state.timers.forEach(clearInterval); state.timers = []; }

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch(path, { ...opts, headers, body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (res.status === 401 && !path.startsWith("/api/auth")) { logout(false); throw new Error("Please log in."); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : (data.detail ? JSON.stringify(data.detail) : res.statusText));
  return data;
}

/* Minimal SAFE markdown for AI tutor text (escape first, then format). */
function safeMd(text) {
  const parts = String(text).split(/```(?:\w+)?\n?/);
  return parts.map((chunk, i) => {
    if (i % 2) return `<pre><code>${esc(chunk)}</code></pre>`;
    let h = esc(chunk)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/^### (.*)$/gm, "<h4>$1</h4>").replace(/^## (.*)$/gm, "<h3>$1</h3>");
    h = h.replace(/(^|\n)((?:\s*[-*] .*(?:\n|$))+)/g, (m, pre, list) =>
      pre + "<ul>" + list.trim().split(/\n/).map(l => "<li>" + l.replace(/^\s*[-*] /, "") + "</li>").join("") + "</ul>");
    h = h.replace(/(^|\n)((?:\s*\d+\. .*(?:\n|$))+)/g, (m, pre, list) =>
      pre + "<ol>" + list.trim().split(/\n/).map(l => "<li>" + l.replace(/^\s*\d+\. /, "") + "</li>").join("") + "</ol>");
    return h.split(/\n{2,}/).map(p => /^\s*<(ul|ol|h\d|pre)/.test(p) ? p : `<p>${p.replace(/\n/g, "<br>")}</p>`).join("");
  }).join("");
}

/* ---------- auth ---------- */
function setUser(user) {
  state.user = user;
  $("#adminLink").hidden = !(user && user.is_admin);
  $("#topRight").innerHTML = user
    ? `<span class="small uname">${esc(user.name || user.email)}</span><button class="link" id="logoutBtn" style="color:#fff;white-space:nowrap">Log out</button>`
    : `<a href="#/login">Log in</a><a href="#/register" class="btn primary" style="padding:4px 10px">Start free</a>`;
  if (user) $("#logoutBtn").onclick = () => logout(true);
}
function logout(go) {
  state.token = null; localStorage.removeItem("token"); setUser(null);
  if (go) location.hash = "#/";
}

/* ---------- study time heartbeat (only while page visible and the learner is active) ---------- */
let lastActivity = Date.now();
["mousemove", "keydown", "scroll", "touchstart", "click"].forEach(ev => addEventListener(ev, () => lastActivity = Date.now(), { passive: true }));
setInterval(() => {
  if (!state.token || document.hidden || Date.now() - lastActivity > 120000) return;
  api("/api/progress/heartbeat", { method: "POST", body: { seconds: 60, path: location.hash } }).catch(() => {});
}, 60000);

/* ---------- router ---------- */
const routes = [];
function route(pattern, fn, opts = {}) { routes.push({ re: new RegExp("^" + pattern + "$"), fn, ...opts }); }

async function render() {
  clearTimers();
  $("#sidebar").classList.remove("open");
  const hash = location.hash.replace(/^#/, "") || "/";
  const [path, query] = hash.split("?");
  const params = Object.fromEntries(new URLSearchParams(query || ""));
  for (const r of routes) {
    const m = path.match(r.re);
    if (!m) continue;
    if (!r.public && !state.token) { location.hash = "#/login"; return; }
    $$("[data-nav]").forEach(a => a.classList.toggle("active", hash.startsWith(a.getAttribute("href").slice(1))));
    app.innerHTML = `<p class="muted">Loading…</p>`;
    try { await r.fn(...m.slice(1).map(decodeURIComponent), params); }
    catch (e) { app.innerHTML = `<div class="card"><h2>Something went wrong</h2><p>${esc(e.message)}</p></div>`; }
    window.scrollTo(0, 0); app.focus();
    return;
  }
  app.innerHTML = `<div class="card"><h2>Page not found</h2><a href="#/dashboard">Go to dashboard</a></div>`;
}
addEventListener("hashchange", render);
$("#menuBtn").onclick = () => $("#sidebar").classList.toggle("open");

async function getBlueprint() {
  if (!state.blueprint) state.blueprint = await api("/api/blueprint");
  return state.blueprint;
}

/* ---------- reusable question widget ---------- */
function questionHTML(q, idx, opts = {}) {
  const type = q.qtype === "multi" ? "checkbox" : "radio";
  const hint = q.qtype === "multi" ? `<span class="pill accent">Select ${q.select_count}</span>` : "";
  return `<div class="q" data-qid="${esc(q.id)}">
    <div class="meta">${opts.examMode   /* like the real exam: no domain, objective, ID or difficulty hints */
      ? `<span class="pill">Question ${idx + 1}</span>`
      : `<span class="pill">${idx != null ? "Q" + (idx + 1) + " · " : ""}${esc(q.id)}</span>
      <span class="pill">Domain ${q.domain_id}: ${DOMAIN_SHORT[q.domain_id]}</span><span class="pill">Obj ${esc(q.objective_id)}</span>
      <span class="pill">${esc(q.difficulty)}</span>`}${hint}
      ${q.scenario ? `<span class="pill">${esc(q.scenario)}</span>` : ""}</div>
    <div class="stem">${q.stem_html}</div>
    <div class="opts">${q.options.map(o => `<label class="opt" data-key="${o.key}">
      <input type="${type}" name="q-${esc(q.id)}-${idx ?? ""}" value="${o.key}"><div><strong>${o.key}.</strong> ${o.html}</div></label>`).join("")}</div>
    <div class="feedback"></div></div>`;
}
function selectedKeys(el) { return $$("input:checked", el).map(i => i.value).sort(); }
function showReview(el, full, selected, isCorrect) {
  $$("input", el).forEach(i => { i.disabled = true; i.checked = selected.includes(i.value); });
  full.options.forEach(o => {
    const lab = $(`.opt[data-key="${o.key}"]`, el);
    lab.classList.toggle("correct", o.is_correct);
    lab.classList.toggle("wrong", !o.is_correct && selected.includes(o.key));
    if (!$(".why", lab)) lab.lastElementChild.insertAdjacentHTML("beforeend", `<div class="why">${o.why_html}</div>`);
  });
  $(".feedback", el).innerHTML = `<div class="verdict ${isCorrect ? "ok" : "bad"}">${isCorrect ? "Correct" : "Not quite"} — answer: ${full.correct.join(", ")}</div>
    <div class="explain"><strong>Explanation.</strong> ${full.explanation_html}</div>
    <div class="trap"><strong>Exam trap.</strong> ${full.trap_html}</div>
    <div class="row" style="margin-top:8px"><button class="link" data-tutor>Ask the AI tutor to explain this</button>
    <button class="link" data-bm>☆ Bookmark question</button></div>`;
  $("[data-tutor]", el).onclick = () => { sessionStorage.setItem("tutorCtx", JSON.stringify({ question_id: full.id, selected })); location.hash = "#/tutor"; };
  $("[data-bm]", el).onclick = async () => { await api("/api/bookmarks", { method: "POST", body: { kind: "question", ref: full.id } }); toast("Bookmarked"); };
}
function wireInstantCheck(el, q, context) {
  const btn = document.createElement("button");
  btn.className = "primary"; btn.textContent = "Check answer"; btn.style.marginTop = "6px";
  $(".feedback", el).before(btn);
  btn.onclick = async () => {
    const sel = selectedKeys(el);
    if (!sel.length) return toast("Choose an answer first");
    if (q.qtype === "multi" && sel.length !== q.select_count) return toast(`Select exactly ${q.select_count} options`);
    btn.disabled = true;
    const r = await api(`/api/questions/${q.id}/answer`, { method: "POST", body: { selected: sel, context } });
    btn.remove(); showReview(el, r.question, sel, r.is_correct);
  };
}

/* ---------- SVG bar chart ---------- */
function barChart(items, { max = 1, fmt = pct, height = 170 } = {}) {
  const w = Math.max(300, items.length * 56), bw = 30, top = 18, base = height - 30;
  const bars = items.map((it, i) => {
    const x = 20 + i * 56, v = it.value == null ? 0 : it.value, h = (base - top) * (v / max);
    return `<rect x="${x}" y="${base - h}" width="${bw}" height="${h}" rx="4" fill="${it.color || "#c2410c"}"></rect>
      <text x="${x + bw / 2}" y="${base - h - 4}" text-anchor="middle">${it.value == null ? "n/a" : fmt(v)}</text>
      <text x="${x + bw / 2}" y="${base + 14}" text-anchor="middle">${esc(it.label)}</text>`;
  }).join("");
  return `<svg class="bars" viewBox="0 0 ${w} ${height}" width="100%" style="max-width:${Math.round(w * 1.4)}px" role="img"><line x1="10" x2="${w}" y1="${base}" y2="${base}" stroke="#ddd"/>${bars}</svg>`;
}

/* ================= PAGES ================= */

route("/", async () => {
  if (state.token) { location.hash = "#/dashboard"; return; }
  app.innerHTML = `<section class="hero">
    <h1>Prepare for the Claude Certified Architect – Foundations exam in 14 days</h1>
    <p class="muted" style="font-size:1.1rem">Two hours a day. Plain-English lessons, architecture diagrams, runnable Python labs,
    500+ original scenario questions, four full timed mock exams, spaced-repetition flashcards and an AI tutor.</p>
    <div class="row"><a class="btn primary" href="#/register">Create a free account</a><a class="btn" href="#/login">Log in</a></div></section>
    <div class="grid" style="margin-top:24px">
      ${[["Agentic Architecture & Orchestration", "27%"], ["Claude Code Configuration & Workflows", "20%"], ["Prompt Engineering & Structured Output", "20%"],
         ["Tool Design & MCP Integration", "18%"], ["Context Management & Reliability", "15%"]]
      .map(([n, w]) => `<div class="card stat"><div class="num">${w}</div><div class="lbl">${n}</div></div>`).join("")}
    </div>
    <div class="card"><h2 style="margin-top:0">How it works</h2>
      <ol><li>Follow the 14-day plan: each day has lessons, a lab and an assessment.</li>
      <li>Every lesson starts with a simple explanation and an everyday analogy, then the real architecture and Python code.</li>
      <li>Practice with scenario questions that explain why every option is right or wrong.</li>
      <li>Take timed 60-question mocks and get domain-level readiness feedback.</li></ol>
      <p class="notice small">Honest note: no course can guarantee a passing score. This platform measures your preparation and shows your gaps.
      The official exam uses a scaled score (720/1000 pass reference); our percentages are not converted to that scale.</p></div>`;
}, { public: true });

function authForm(mode) {
  const reg = mode === "register";
  app.innerHTML = `<div class="card form"><h1>${reg ? "Create your account" : "Log in"}</h1>
    <form id="f">${reg ? `<label for="name">Name</label><input id="name" autocomplete="name">` : ""}
    <label for="email">E-mail</label><input id="email" type="email" required autocomplete="email">
    <label for="pw">Password ${reg ? "(8+ characters)" : ""}</label><input id="pw" type="password" required minlength="${reg ? 8 : 1}" autocomplete="${reg ? "new-password" : "current-password"}">
    ${reg ? `<label for="lvl">Experience level</label><select id="lvl"><option value="beginner">Beginner — new to Claude/LLM apps</option>
      <option value="intermediate">Intermediate — built something with an LLM API</option><option value="advanced">Advanced — shipped agents</option></select>
      <label for="mins">Daily study time</label><select id="mins"><option value="60">1 hour</option><option value="90">1.5 hours</option>
      <option value="120" selected>2 hours (recommended)</option><option value="180">3 hours</option></select>` : ""}
    <p><button class="primary" type="submit">${reg ? "Create account" : "Log in"}</button></p>
    <p class="small muted">${reg ? `Already registered? <a href="#/login">Log in</a>` : `New here? <a href="#/register">Create an account</a>`}</p></form></div>`;
  $("#f").onsubmit = async e => {
    e.preventDefault();
    try {
      const body = reg ? { name: $("#name").value, email: $("#email").value, password: $("#pw").value,
        experience_level: $("#lvl").value, daily_minutes: +$("#mins").value } : { email: $("#email").value, password: $("#pw").value };
      const r = await api(`/api/auth/${mode}`, { method: "POST", body });
      state.token = r.token; localStorage.setItem("token", r.token); setUser(r.user);
      location.hash = reg ? "#/plan" : (r.user.resume_path || "#/dashboard");
    } catch (err) { toast(err.message); }
  };
}
route("/login", () => authForm("login"), { public: true });
route("/register", () => authForm("register"), { public: true });

route("/dashboard", async () => {
  const d = await api("/api/analytics/dashboard");
  const r = d.readiness;
  const lvlClass = { strong: "ok", approaching: "ok", developing: "warn", early: "bad", insufficient: "" }[r.level];
  app.innerHTML = `<h1>Welcome${d.user.name ? ", " + esc(d.user.name) : ""}</h1>
    <div class="row" style="margin-bottom:14px">
      <a class="btn primary" href="#/day/${d.next_day}">Continue: Day ${d.next_day}</a>
      ${d.user.resume_path ? `<a class="btn" href="${esc(d.user.resume_path)}">Resume where you stopped</a>` : ""}
      <a class="btn" href="#/flashcards">Review flashcards</a></div>
    <div class="grid">
      <div class="card stat"><div class="num">${d.completion_percent}%</div><div class="lbl">Course completion (${d.units.done}/${d.units.total} lessons, labs & assessments)</div>${bar(d.completion_percent)}</div>
      <div class="card stat"><div class="num">${d.streak_days}</div><div class="lbl">Day study streak (≥1 active minute/day)</div></div>
      <div class="card stat"><div class="num">${Math.floor(d.study_minutes_total / 60)}h ${d.study_minutes_total % 60}m</div><div class="lbl">Active study time (target ${d.user.daily_minutes} min/day)</div></div>
      <div class="card stat"><div class="num">${pct(d.overall_accuracy)}</div><div class="lbl">Accuracy over ${d.questions_answered} distinct questions</div></div>
    </div>
    <div class="card"><div class="row"><h2 style="margin:0">Certification readiness</h2><span class="pill ${lvlClass}">${esc(r.label)}</span></div>
      <p>${esc(r.message)}</p>${d.weighted_accuracy != null ? `<p class="small muted">Exam-weighted accuracy (recent answers): <strong>${pct(d.weighted_accuracy)}</strong></p>` : ""}</div>
    <div class="card"><h2 style="margin-top:0">Domain progress</h2>
      <table><tr><th>Domain</th><th>Weight</th><th>Lessons</th><th>Recent accuracy</th></tr>
      ${d.domains.map(x => `<tr><td><a href="#/domain/${x.id}">${esc(x.name)}</a></td><td>${Math.round(x.weight * 100)}%</td>
        <td>${x.lessons_done}/${x.lessons_total} ${bar(100 * x.lessons_done / Math.max(1, x.lessons_total))}</td>
        <td>${pct(x.accuracy)} <span class="small muted">(${x.answered} answers)</span></td></tr>`).join("")}</table></div>
    ${d.weak_objectives.length ? `<div class="card"><h2 style="margin-top:0">Weak objectives to revisit</h2><ul>${d.weak_objectives.map(w =>
      `<li><a href="#/questions?objective=${w.id}">${w.id} ${esc(w.title)}</a> — ${pct(w.accuracy)} of ${w.answered}</li>`).join("")}</ul></div>` : ""}`;
});

route("/plan", async () => {
  const days = await api("/api/days");
  app.innerHTML = `<h1>Your 14-day plan</h1><p class="muted">Each day: lessons → hands-on lab → assessment (pass mark 70%). Your daily time: ${state.user?.daily_minutes ?? 120} minutes — change it in <a href="#/settings">Settings</a>.</p>
    ${days.map(d => `<a href="#/day/${d.id}" style="text-decoration:none;color:inherit"><div class="card"><div class="row">
      <strong>Day ${d.id}</strong><span>${esc(d.title)}</span><span class="spacer"></span>
      ${d.assessment ? `<span class="pill ${d.assessment.passed ? "ok" : "warn"}">Assessment best ${pct(d.assessment.best)}</span>` : ""}
      ${d.lab_done ? `<span class="pill ok">Lab done</span>` : ""}<span class="pill">${d.lessons_done}/${d.lessons_total} lessons</span></div>
      <p class="small muted" style="margin:.4em 0">${esc(d.focus)}</p>${bar(d.percent)}</div></a>`).join("")}`;
});

route("/day/(\\d+)", async id => {
  const d = await api(`/api/days/${id}`);
  const scale = (d.minutes_budget || 120) / 120;
  app.innerHTML = `<p class="small"><a href="#/plan">← 14-day plan</a></p><h1>Day ${d.id}: ${esc(d.title)}</h1><p class="muted">${esc(d.focus)}</p>
    <div class="card"><h2 style="margin-top:0">Learning objectives</h2><p>${d.objectives.length ? d.objectives.map(o => `<span class="pill">${o}</span>`).join(" ") : "Full exam review"}</p>
      <h3>Today's schedule</h3>${d.plan_html}${scale !== 1 ? `<p class="small muted">Your budget is ${d.minutes_budget} minutes: multiply each block by ${scale.toFixed(2)}.</p>` : ""}</div>
    <div class="card"><h2 style="margin-top:0">Lessons</h2>${d.lessons.map(l => `<div class="row" style="margin:6px 0">
      <span>${l.completed ? "✅" : "⬜"}</span><a href="#/lesson/${l.slug}">${esc(l.title)}</a><span class="pill">${l.minutes} min</span></div>`).join("") || "<p>See exam strategy and mock exams.</p>"}</div>
    <div class="card"><h2 style="margin-top:0">Hands-on lab: ${esc(d.lab.title || "")}</h2><p>${esc(d.lab.description || "")}</p>
      <div class="row"><a class="btn" href="#/source?path=${encodeURIComponent(d.lab.path || "")}">View code</a>
      <button id="labDone" class="${d.lab_done ? "" : "primary"}">${d.lab_done ? "Lab completed ✓ (undo)" : "Mark lab complete"}</button></div>
      <p class="small muted">Run it locally: <code>python ${esc(d.lab.path || "")}</code> (add <code>--offline</code> to practise without an API key).</p></div>
    <div class="card"><h2 style="margin-top:0">Daily assessment</h2>
      <p>${d.assessment ? `Best score ${pct(d.assessment.best)} after ${d.assessment.attempts} attempt(s). ${d.assessment.passed ? "Passed ✓" : "Pass mark 70%."}` : "15–20 exam-style questions on today's objectives. Pass mark 70%."}</p>
      <a class="btn primary" href="#/assessment/${d.id}">${d.assessment ? "Retake" : "Start"} assessment</a>
      ${+id === 14 ? ` <a class="btn" href="#/exams">Go to full mock exams</a>` : ""}</div>
    <div class="card"><h2 style="margin-top:0">Revision notes</h2>${d.revision_html}</div>`;
  $("#labDone").onclick = async () => {
    if (d.lab_done) await api(`/api/progress/complete/lab/${d.id}`, { method: "DELETE" });
    else await api("/api/progress/complete", { method: "POST", body: { kind: "lab", ref: String(d.id) } });
    render();
  };
});

route("/assessment/(\\d+)", async id => {
  const a = await api(`/api/days/${id}/assessment`);
  app.innerHTML = `<p class="small"><a href="#/day/${id}">← Day ${id}</a></p><h1>Day ${id} assessment</h1>
    <p class="muted">${a.questions.length} questions · pass mark ${a.pass_mark * 100}% · answers are revealed after you submit.</p>
    <div id="qs">${a.questions.map((q, i) => questionHTML(q, i)).join("")}</div><button class="primary" id="sub">Submit assessment</button>`;
  $("#sub").onclick = async () => {
    const answers = {};
    $$(".q").forEach(el => answers[el.dataset.qid] = selectedKeys(el));
    const blank = Object.values(answers).filter(v => !v.length).length;
    if (blank && !confirm(`${blank} question(s) unanswered. Submit anyway?`)) return;
    const r = await api(`/api/days/${id}/assessment`, { method: "POST", body: { answers } });
    r.review.forEach(rv => showReview($(`.q[data-qid="${rv.question.id}"]`), rv.question, rv.selected, rv.is_correct));
    $("#sub").remove();
    $("#qs").insertAdjacentHTML("beforebegin", `<div class="card"><h2 style="margin:0">Score: ${r.correct}/${r.total} (${pct(r.score)})
      <span class="pill ${r.passed ? "ok" : "bad"}">${r.passed ? "Passed" : "Below 70% — review and retake"}</span></h2>
      <p class="small">Read every explanation below, including for questions you got right.</p></div>`);
    window.scrollTo(0, 0);
  };
});

route("/domains", async () => {
  const bp = await getBlueprint();
  app.innerHTML = `<h1>Exam domains & official objectives</h1>
    <p class="notice small">${esc(bp[0]?.objectives[0]?.source_note || "")}</p>
    ${bp.map(d => `<div class="card"><div class="row"><h2 style="margin:0"><a href="#/domain/${d.id}">Domain ${d.id}: ${esc(d.name)}</a></h2>
      <span class="pill accent">${Math.round(d.weight * 100)}%</span></div><p class="muted">${esc(d.summary)}</p>
      <ul>${d.objectives.map(o => `<li><strong>${o.id}</strong> ${esc(o.title)} <span class="small muted">· ${o.lessons.length} lesson(s) · ${o.question_count} questions</span></li>`).join("")}</ul></div>`).join("")}`;
});

route("/domain/(\\d+)", async id => {
  const bp = await getBlueprint();
  const d = bp.find(x => x.id === +id);
  const lessons = (await api("/api/lessons")).filter(l => l.domain_id === +id);
  app.innerHTML = `<p class="small"><a href="#/domains">← Domains</a></p><h1>Domain ${d.id}: ${esc(d.name)} <span class="pill accent">${Math.round(d.weight * 100)}%</span></h1>
    <p>${esc(d.summary)}</p>
    <div class="card"><h2 style="margin-top:0">Lessons</h2>${lessons.map(l => `<div class="row" style="margin:6px 0"><span>${l.completed ? "✅" : "⬜"}</span>
      <a href="#/lesson/${l.slug}">${esc(l.title)}</a><span class="pill">Day ${l.day}</span><span class="pill">${l.minutes} min</span></div>`).join("")}</div>
    ${d.objectives.map(o => `<div class="card"><h3 style="margin-top:0">${o.id} — ${esc(o.title)}</h3>
      <p class="small muted">Last reviewed ${esc(o.last_reviewed)}</p>
      <strong>Knowledge</strong><ul>${o.knowledge.map(k => `<li>${esc(k)}</li>`).join("")}</ul>
      <strong>Skills</strong><ul>${o.skills.map(k => `<li>${esc(k)}</li>`).join("")}</ul>
      <div class="row">${o.lessons.map(l => `<a class="btn" href="#/lesson/${l.slug}">${esc(l.title)}</a>`).join("")}
      <a class="btn primary" href="#/questions?objective=${o.id}">Practise ${o.question_count} questions</a></div></div>`).join("")}`;
});

route("/lesson/([\\w-]+)", async (slug, params) => {
  const l = await api(`/api/lessons/${slug}`);
  const tabs = [...l.sections.map(s => s.title), "Quiz"];
  const active = params.tab && tabs.includes(params.tab) ? params.tab : tabs[0];
  app.innerHTML = `<p class="small"><a href="#/day/${l.day}">← Day ${l.day}</a> · <a href="#/domain/${l.domain_id}">Domain ${l.domain_id}</a></p>
    <h1>${esc(l.title)}</h1>
    <div class="row small"><span class="pill">${l.minutes} min</span>${l.objective_details.map(o => `<span class="pill accent" title="${esc(o.title)}">Objective ${o.id}</span>`).join("")}
      <span class="muted">Last reviewed ${esc(l.last_reviewed)}</span><span class="spacer"></span>
      <button id="bm">${l.bookmarked ? "★ Bookmarked" : "☆ Bookmark"}</button></div>
    <p class="small muted">Covers: ${l.subtopics.map(esc).join(" · ")}</p>
    <div class="tabs" role="tablist">${tabs.map(t => `<button role="tab" data-tab="${esc(t)}" class="${t === active ? "active" : ""}">${esc(t)}</button>`).join("")}</div>
    <div id="tabBody" class="lesson-body"></div>
    <div class="card" style="margin-top:20px"><div class="row">
      ${l.prev ? `<a class="btn" href="#/lesson/${l.prev}">← Previous</a>` : ""}<span class="spacer"></span>
      <button id="done" class="${l.completed ? "" : "primary"}">${l.completed ? "Completed ✓ (undo)" : "Mark lesson complete"}</button>
      <button id="askTutor">Ask the tutor</button>
      ${l.next ? `<a class="btn" href="#/lesson/${l.next}">Next →</a>` : ""}</div>
      ${l.docs.length ? `<p class="small">Official documentation: ${l.docs.map(u => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u.replace(/^https?:\/\//, ""))}</a>`).join(" · ")}</p>` : ""}</div>`;
  const show = async t => {
    $$(".tabs button").forEach(b => b.classList.toggle("active", b.dataset.tab === t));
    history.replaceState(null, "", `#/lesson/${slug}?tab=${encodeURIComponent(t)}`);
    if (t !== "Quiz") { $("#tabBody").innerHTML = l.sections.find(s => s.title === t).html; return; }
    const qs = await api(`/api/lessons/${slug}/quiz`);
    $("#tabBody").innerHTML = `<p class="muted">Knowledge check: ${qs.length} questions on this lesson's objectives. Each is checked instantly with a full explanation.</p>` +
      qs.map((q, i) => questionHTML(q, i)).join("");
    qs.forEach(q => wireInstantCheck($(`.q[data-qid="${q.id}"]`), q, `lesson:${slug}`));
  };
  $$(".tabs button").forEach(b => b.onclick = () => show(b.dataset.tab));
  show(active);
  $("#done").onclick = async () => {
    if (l.completed) await api(`/api/progress/complete/lesson/${slug}`, { method: "DELETE" });
    else { await api("/api/progress/complete", { method: "POST", body: { kind: "lesson", ref: slug } }); toast("Lesson completed"); }
    l.completed = !l.completed; $("#done").textContent = l.completed ? "Completed ✓ (undo)" : "Mark lesson complete";
    $("#done").className = l.completed ? "" : "primary";
  };
  $("#bm").onclick = async () => {
    if (l.bookmarked) await api(`/api/bookmarks/lesson/${slug}`, { method: "DELETE" });
    else await api("/api/bookmarks", { method: "POST", body: { kind: "lesson", ref: slug } });
    l.bookmarked = !l.bookmarked; $("#bm").textContent = l.bookmarked ? "★ Bookmarked" : "☆ Bookmark";
  };
  $("#askTutor").onclick = () => { sessionStorage.setItem("tutorCtx", JSON.stringify({ lesson_slug: slug })); location.hash = "#/tutor"; };
});

route("/labs", async () => {
  const [labs, projects] = await Promise.all([api("/api/labs"), api("/api/projects")]);
  app.innerHTML = `<h1>Labs & projects</h1>
    <div class="card"><h2 style="margin-top:0">Setup (once)</h2><pre><code>python -m venv .venv && source .venv/bin/activate
pip install -r labs/requirements.txt
ant auth login        # or: export ANTHROPIC_API_KEY=...
python labs/daily/day01_first_call.py            # real API
python labs/daily/day01_first_call.py --offline  # scripted fake Claude, no key needed</code></pre>
    <p class="small muted">Offline mode replays a scripted model so you can study the control flow for free; the code paths are identical.</p></div>
    <h2>Six end-to-end projects</h2><div class="grid">${projects.map(p => `<div class="card"><h3 style="margin-top:0"><a href="#/project/${p.slug}">${esc(p.title)}</a></h3>
      <p class="small">${esc(p.summary)}</p><p>${p.objectives.map(o => `<span class="pill">${o}</span>`).join(" ")} ${p.done ? `<span class="pill ok">done</span>` : ""}</p></div>`).join("")}</div>
    <h2>Daily labs</h2>${labs.map(l => `<div class="card"><div class="row"><strong>Day ${l.day}</strong><span>${esc(l.title)}</span>
      <span class="spacer"></span>${l.done ? `<span class="pill ok">done</span>` : ""}<span class="pill">${l.minutes} min</span></div>
      <p class="small">${esc(l.description)}</p><a href="#/source?path=${encodeURIComponent(l.path)}">View code</a> · <a href="#/day/${l.day}">Day page</a></div>`).join("")}`;
});

route("/project/([\\w-]+)", async slug => {
  const p = await api(`/api/projects/${slug}`);
  app.innerHTML = `<p class="small"><a href="#/labs">← Labs & projects</a></p><h1>${esc(p.title)}</h1>
    <div class="row">${p.objectives.map(o => `<span class="pill accent">Objective ${o}</span>`).join("")}<span class="spacer"></span>
    <button id="pdone" class="${p.done ? "" : "primary"}">${p.done ? "Completed ✓" : "Mark project complete"}</button></div>
    <div class="card lesson-body">${p.readme_html}</div>
    <div class="card"><h2 style="margin-top:0">Source files</h2><ul>${p.files.map(f => `<li><a href="#/source?path=${encodeURIComponent(f)}">${esc(f)}</a></li>`).join("")}</ul></div>`;
  $("#pdone").onclick = async () => { if (!p.done) { await api("/api/progress/complete", { method: "POST", body: { kind: "project", ref: slug } }); toast("Project completed"); render(); } };
});

route("/source", async (params) => {
  const s = await api(`/api/source?path=${encodeURIComponent(params.path || "")}`);
  app.innerHTML = `<p class="small"><a href="javascript:history.back()">← Back</a></p><h1 style="font-size:1.2rem"><code>${esc(s.path)}</code></h1>
    <div class="row"><button id="copy">Copy</button></div><pre><code>${esc(s.content)}</code></pre>`;
  $("#copy").onclick = () => navigator.clipboard.writeText(s.content).then(() => toast("Copied"));
});

route("/questions", async params => {
  const bp = await getBlueprint();
  const f = { domain: params.domain || "", objective: params.objective || "", difficulty: params.difficulty || "", qtype: params.qtype || "", status: params.status || "all" };
  const offset = +(params.offset || 0);
  const qs = new URLSearchParams({ ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), limit: 10, offset });
  const data = await api(`/api/questions?${qs}`);
  const opt = (v, cur, label) => `<option value="${v}" ${String(cur) === String(v) ? "selected" : ""}>${label}</option>`;
  app.innerHTML = `<h1>Question bank</h1><p class="muted">Original scenario questions mapped to official objectives. Answer to see why every option is right or wrong.</p>
    <div class="card row">
      <select id="fd" style="max-width:200px">${opt("", f.domain, "All domains")}${bp.map(d => opt(d.id, f.domain, `D${d.id} ${DOMAIN_SHORT[d.id]}`)).join("")}</select>
      <select id="fo" style="max-width:220px">${opt("", f.objective, "All objectives")}${bp.flatMap(d => d.objectives).map(o => opt(o.id, f.objective, `${o.id} (${o.question_count})`)).join("")}</select>
      <select id="ff" style="max-width:140px">${opt("", f.difficulty, "Any difficulty")}${["easy", "medium", "hard"].map(x => opt(x, f.difficulty, x)).join("")}</select>
      <select id="ft" style="max-width:170px">${opt("", f.qtype, "Any type")}${opt("single", f.qtype, "Single answer")}${opt("multi", f.qtype, "Multiple response")}</select>
      <select id="fs" style="max-width:170px">${[["all", "All"], ["unanswered", "Not yet answered"], ["wrong", "Got wrong last time"], ["bookmarked", "Bookmarked"]].map(([v, t]) => opt(v, f.status, t)).join("")}</select>
      <button class="primary" id="apply">Apply</button></div>
    <p class="small muted">${data.total} matching questions · showing ${data.total ? offset + 1 : 0}–${Math.min(offset + 10, data.total)}</p>
    <div id="list">${data.items.map((q, i) => questionHTML(q, offset + i)).join("")}</div>
    <div class="row">${offset > 0 ? `<button id="prev">← Previous 10</button>` : ""}<span class="spacer"></span>${offset + 10 < data.total ? `<button id="next">Next 10 →</button>` : ""}</div>`;
  const go = off => {
    const p = new URLSearchParams({ domain: $("#fd").value, objective: $("#fo").value, difficulty: $("#ff").value, qtype: $("#ft").value, status: $("#fs").value, offset: off });
    location.hash = "#/questions?" + [...p].filter(([, v]) => v !== "").map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  };
  $("#apply").onclick = () => go(0);
  if ($("#prev")) $("#prev").onclick = () => go(offset - 10);
  if ($("#next")) $("#next").onclick = () => go(offset + 10);
  for (const q of data.items) {
    const el = $(`.q[data-qid="${q.id}"]`);
    if (q.status !== "unanswered") $(".meta", el).insertAdjacentHTML("beforeend", `<span class="pill ${q.status === "correct" ? "ok" : "bad"}">last: ${q.status}</span>`);
    wireInstantCheck(el, q, "practice");
  }
});

route("/exams", async () => {
  const d = await api("/api/exams");
  app.innerHTML = `<h1>Mock examinations</h1>
    <div class="card"><p><strong>Format:</strong> ${d.format.questions} questions · ${d.format.minutes} minutes · multiple-choice and multiple-response · grouped by scenario ·
      domain quotas ${Object.entries(d.format.quotas).map(([k, v]) => `D${k}: ${v}`).join(", ")}. No hints or explanations until you submit.
      The timer is enforced by the server: the exam is submitted automatically when time runs out.</p>
      <p class="notice small">${esc(d.format.disclaimer)}</p></div>
    <div class="grid">${d.exams.map(e => `<div class="card"><h3 style="margin-top:0">${esc(e.title)}</h3><p class="small">${esc(e.description)}</p>
      <button class="primary" data-start="${e.key}">Start</button></div>`).join("")}</div>
    <h2>Your attempts</h2>${d.attempts.length ? `<table><tr><th>#</th><th>Exam</th><th>Started</th><th>Status</th><th>Score</th><th></th></tr>
      ${d.attempts.map(a => `<tr><td>${a.id}</td><td>${esc(a.exam_key)}</td><td>${new Date(a.started_at).toLocaleString()}</td><td>${a.status}</td>
      <td>${a.percent != null ? pct(a.percent) : "—"}</td><td><a href="#/${a.status === "in_progress" ? "exam" : "exam-result"}/${a.id}">${a.status === "in_progress" ? "Resume" : "Review"}</a></td></tr>`).join("")}</table>` : `<p class="muted">No attempts yet.</p>`}`;
  $$("[data-start]").forEach(b => b.onclick = async () => {
    if (!confirm("Start a 120-minute timed exam now? The clock keeps running even if you close the page.")) return;
    const r = await api(`/api/exams/${b.dataset.start}/start`, { method: "POST" });
    if (r.resumed) toast("You already have an exam in progress — resuming it.");
    location.hash = `#/exam/${r.attempt_id}`;
  });
});

route("/exam/(\\d+)", async id => {
  const a = await api(`/api/exams/attempts/${id}`);
  if (a.status !== "in_progress") { location.hash = `#/exam-result/${id}`; return; }
  let cur = 0;
  const answers = { ...a.answers }; const flagged = new Set(a.flagged);
  const deadline = Date.now() + a.remaining_seconds * 1000;
  app.innerHTML = `<div class="exam-bar"><div class="row"><strong>Mock exam (${esc(a.exam_key)})</strong><span class="spacer"></span>
      <span>Answered <span id="cnt"></span>/${a.questions.length}</span><span class="timer" id="timer"></span>
      <button class="primary" id="submit">Submit exam</button></div><div class="navgrid" id="nav"></div></div><div id="qbox"></div>
    <div class="row"><button id="prev">← Previous</button><button id="flag">⚑ Flag for review</button><span class="spacer"></span><button id="next">Next →</button></div>`;
  const goTo = i => { cur = i; draw(); window.scrollTo({ top: 0 }); };   // show the new question from its start
  const drawNav = () => {
    $("#nav").innerHTML = a.questions.map((q, i) => `<button data-i="${i}" class="${(answers[q.id] || []).length ? "answered" : ""} ${flagged.has(q.id) ? "flagged" : ""} ${i === cur ? "current" : ""}" aria-label="Question ${i + 1}">${i + 1}</button>`).join("");
    $$("#nav button").forEach(b => b.onclick = () => goTo(+b.dataset.i));
    $("#cnt").textContent = a.questions.filter(q => (answers[q.id] || []).length).length;
    const curBtn = $("#nav .current"), nav = $("#nav");            // keep the current question visible on phones
    if (curBtn && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = curBtn.offsetLeft - nav.clientWidth / 2;
  };
  const save = async (qid, extra = {}) => {
    try { await api(`/api/exams/attempts/${id}/answer`, { method: "PUT", body: { question_id: qid, selected: answers[qid] || [], ...extra } }); }
    catch (e) { toast(e.message); if (/Time is up/.test(e.message)) location.hash = `#/exam-result/${id}`; }
  };
  const draw = () => {
    const q = a.questions[cur];
    const prevScn = cur > 0 ? a.questions[cur - 1].scenario : null;
    $("#qbox").innerHTML = (q.scenario && q.scenario !== prevScn ? `<p class="pill accent">Scenario: ${esc(q.scenario)}</p>` : "") + questionHTML(q, cur, { examMode: true });
    const el = $(".q");
    $$("input", el).forEach(i => { i.checked = (answers[q.id] || []).includes(i.value); i.onchange = () => { answers[q.id] = selectedKeys(el); drawNav(); save(q.id); }; });
    $("#flag").textContent = flagged.has(q.id) ? "⚑ Unflag" : "⚑ Flag for review";
    $("#prev").disabled = cur === 0; $("#next").disabled = cur === a.questions.length - 1;
    drawNav();
  };
  $("#prev").onclick = () => goTo(cur - 1);
  $("#next").onclick = () => goTo(cur + 1);
  $("#flag").onclick = () => { const q = a.questions[cur]; flagged.has(q.id) ? flagged.delete(q.id) : flagged.add(q.id); save(q.id, { flagged: flagged.has(q.id) }); draw(); };
  const submit = async auto => {
    if (!auto) {
      const blank = a.questions.filter(q => !(answers[q.id] || []).length).length;
      if (!confirm(`Submit now?${blank ? ` ${blank} question(s) are unanswered.` : ""}${flagged.size ? ` ${flagged.size} flagged.` : ""}`)) return;
    }
    clearTimers(); await api(`/api/exams/attempts/${id}/submit`, { method: "POST" }); location.hash = `#/exam-result/${id}`;
  };
  $("#submit").onclick = () => submit(false);
  const tick = () => {
    const s = Math.max(0, Math.round((deadline - Date.now()) / 1000));
    const t = $("#timer"); if (!t) return;
    t.textContent = `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
    t.classList.toggle("low", s < 600);
    if (s === 0) { toast("Time is up — submitting."); submit(true); }
  };
  tick(); state.timers.push(setInterval(tick, 1000));
  draw();
});

route("/exam-result/(\\d+)", async id => {
  const a = await api(`/api/exams/attempts/${id}`);
  if (a.status === "in_progress") { location.hash = `#/exam/${id}`; return; }
  const r = a.result, ds = Object.entries(r.domain_scores);
  app.innerHTML = `<p class="small"><a href="#/exams">← Mock exams</a></p><h1>Results: ${esc(a.exam_key)}</h1>
    <div class="grid"><div class="card stat"><div class="num">${pct(r.percent)}</div><div class="lbl">${r.correct}/${r.total} correct (raw)</div></div>
      <div class="card stat"><div class="num">${Math.floor(r.time_used_seconds / 60)} min</div><div class="lbl">Time used of 120${r.auto_submitted ? " (auto-submitted)" : ""}</div></div>
      <div class="card stat"><div class="num">${r.unanswered}</div><div class="lbl">Unanswered</div></div></div>
    <div class="card"><h2 style="margin-top:0">Readiness assessment</h2><p><strong>${esc(r.verdict)}</strong></p><p class="small muted">${esc(r.disclaimer)}</p></div>
    <div class="card"><h2 style="margin-top:0">Domain scores</h2>${barChart(ds.map(([k, v]) => ({ label: "D" + k, value: v.percent, color: v.percent >= .72 ? "#15803d" : v.percent >= .6 ? "#a16207" : "#b91c1c" })))}
      <table><tr><th>Domain</th><th>Weight</th><th>Score</th></tr>${ds.map(([k, v]) => `<tr><td>${esc(v.name)}</td><td>${Math.round(v.weight * 100)}%</td><td>${v.correct}/${v.total} (${pct(v.percent)})</td></tr>`).join("")}</table></div>
    ${r.weak_objectives.length ? `<div class="card"><h2 style="margin-top:0">Weak objectives (below 60%)</h2><ul>${r.weak_objectives.map(w => `<li>${w.id} ${esc(w.title)} — ${pct(w.percent)} of ${w.questions}</li>`).join("")}</ul>
      <h3>Recommended revision lessons</h3><ul>${r.recommended_lessons.map(l => `<li><a href="#/lesson/${l.slug}">${esc(l.title)}</a> (Day ${l.day})</li>`).join("")}</ul></div>` : ""}
    <h2>Answer review</h2><div class="row"><label style="margin:0;font-weight:400"><input type="checkbox" id="wrongOnly" style="width:auto"> Show only incorrect / unanswered</label></div>
    <div id="rev">${a.questions.map((q, i) => questionHTML(q, i)).join("")}</div>`;
  a.questions.forEach(q => {
    const sel = a.answers[q.id] || [];
    const ok = JSON.stringify([...sel].sort()) === JSON.stringify([...q.correct].sort());
    const el = $(`.q[data-qid="${q.id}"]`); el.dataset.ok = ok; showReview(el, q, sel, ok);
  });
  $("#wrongOnly").onchange = e => $$("#rev .q").forEach(el => el.hidden = e.target.checked && el.dataset.ok === "true");
});

route("/flashcards", async params => {
  const decks = await api("/api/flashcards/decks");
  const deck = params.deck || "";
  const cards = await api(`/api/flashcards/due?limit=30${deck ? "&deck=" + encodeURIComponent(deck) : ""}`);
  let i = 0;
  app.innerHTML = `<h1>Flashcards</h1><p class="muted">Spaced repetition (SM-2): cards you find hard come back sooner, easy ones later.</p>
    <div class="row">${[`<a class="btn ${deck ? "" : "primary"}" href="#/flashcards">All decks</a>`, ...decks.map(d =>
      `<a class="btn ${d.deck === deck ? "primary" : ""}" href="#/flashcards?deck=${encodeURIComponent(d.deck)}">${esc(d.deck)} <span class="small">(${d.due} due · ${d.learned}/${d.total} learned)</span></a>`)].join("")}</div>
    <div id="fc" style="margin-top:16px"></div>`;
  const show = () => {
    if (i >= cards.length) { $("#fc").innerHTML = `<div class="card"><h2 style="margin-top:0">All caught up 🎉</h2><p>No more cards due${deck ? " in this deck" : ""}. Come back tomorrow.</p></div>`; return; }
    const c = cards[i];
    $("#fc").innerHTML = `<div class="card flash"><span class="pill">${esc(c.deck)} · ${i + 1}/${cards.length}${c.new ? " · new" : ""}</span><div>${c.front_html}</div>
      <div id="back" hidden><hr>${c.back_html}</div></div><div class="row" id="ctl"><button class="primary" id="reveal">Show answer</button></div>`;
    $("#reveal").onclick = () => {
      $("#back").hidden = false;
      $("#ctl").innerHTML = [[1, "Forgot"], [3, "Hard"], [4, "Good"], [5, "Easy"]].map(([g, t]) => `<button data-g="${g}">${t}</button>`).join("");
      $$("#ctl button").forEach(b => b.onclick = async () => { await api(`/api/flashcards/${c.id}/review`, { method: "POST", body: { grade: +b.dataset.g } }); i++; show(); });
    };
  };
  show();
});

route("/tutor", async () => {
  const ctx = JSON.parse(sessionStorage.getItem("tutorCtx") || "null");
  sessionStorage.removeItem("tutorCtx");
  const hist = await api("/api/tutor/history");
  const bp = await getBlueprint();
  app.innerHTML = `<h1>AI Tutor</h1><p class="muted">Ask anything about the exam topics. The tutor explains in plain English, uses analogies, and never assumes you know a term it hasn't explained.
    Answers come from Claude via the server; always cross-check facts with the lessons and official docs.</p>
    ${ctx ? `<p class="notice small">Context attached: ${ctx.lesson_slug ? "lesson " + esc(ctx.lesson_slug) : "question " + esc(ctx.question_id)}</p>` : ""}
    <div class="card"><div class="chat" id="chat">${hist.map(m => `<div class="msg ${m.role}">${m.role === "user" ? esc(m.content) : safeMd(m.content)}</div>`).join("") || `<p class="muted">No messages yet.</p>`}</div></div>
    <div class="card"><textarea id="msg" rows="3" placeholder="e.g. Why does the loop stop on end_turn and not when Claude writes 'done'?" style="font-family:inherit"></textarea>
      <div class="row" style="margin-top:8px"><button class="primary" id="send">Send</button>
      ${ctx?.question_id ? `<button id="whyWrong">Explain my answer</button>` : ""}
      <button data-mode="simplify">Explain more simply</button><button data-mode="example">Another example</button>
      <span class="spacer"></span><button id="clear" class="link">Clear history</button></div></div>
    <div class="card"><h2 style="margin-top:0">Generate a practice question</h2><div class="row">
      <select id="gobj" style="max-width:420px">${bp.flatMap(d => d.objectives).map(o => `<option value="${o.id}">${o.id} ${esc(o.title)}</option>`).join("")}</select>
      <button id="gen">Generate</button></div><div id="genOut"></div></div>`;
  const chat = $("#chat");
  const add = (role, html) => { if (chat.querySelector("p.muted")) chat.innerHTML = ""; chat.insertAdjacentHTML("beforeend", `<div class="msg ${role}">${html}</div>`); chat.lastElementChild.scrollIntoView({ block: "nearest" }); };
  const send = async (mode = "chat") => {
    const text = $("#msg").value.trim();
    if (mode === "chat" && !text) return toast("Type a question first");
    const label = { simplify: "Explain that more simply.", example: "Give me another example.", explain_wrong: "Explain my answer to this question." }[mode] || "";
    add("user", esc(text || label));
    $("#msg").value = ""; add("assistant", `<span class="muted">Thinking…</span>`);
    const pending = chat.lastElementChild;
    try {
      const r = await api("/api/tutor/chat", { method: "POST", body: { message: text, mode, ...(ctx || {}) } });
      pending.innerHTML = safeMd(r.answer);
    } catch (e) { pending.innerHTML = `<span style="color:var(--bad)">${esc(e.message)}</span>`; }
  };
  $("#send").onclick = () => send("chat");
  $("#msg").onkeydown = e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send("chat"); };
  $$("[data-mode]").forEach(b => b.onclick = () => send(b.dataset.mode));
  if ($("#whyWrong")) $("#whyWrong").onclick = () => send("explain_wrong");
  $("#clear").onclick = async () => { await api("/api/tutor/history", { method: "DELETE" }); render(); };
  $("#gen").onclick = async () => {
    $("#genOut").innerHTML = `<p class="muted">Generating…</p>`;
    try {
      const { question: q } = await api("/api/tutor/chat", { method: "POST", body: { mode: "generate_question", objective_id: $("#gobj").value, message: "" } });
      $("#genOut").innerHTML = `<div class="q"><p>${esc(q.stem)}</p>${q.options.map(o => `<label class="opt" data-key="${o.key}"><input type="radio" name="gen" value="${o.key}"><div><strong>${o.key}.</strong> ${esc(o.text)}</div></label>`).join("")}
        <button class="primary" id="gcheck">Check</button><div id="gfb"></div><p class="small muted">AI-generated: not reviewed by an instructor.</p></div>`;
      $("#gcheck").onclick = () => {
        const sel = $("input[name=gen]:checked")?.value;
        q.options.forEach(o => { const lab = $(`#genOut .opt[data-key="${o.key}"]`); lab.classList.toggle("correct", o.key === q.correct); lab.classList.toggle("wrong", o.key === sel && o.key !== q.correct); lab.lastElementChild.insertAdjacentHTML("beforeend", `<div class="why">${esc(o.why)}</div>`); });
        $("#gfb").innerHTML = `<div class="explain">${esc(q.explanation)}</div><div class="trap"><strong>Trap:</strong> ${esc(q.trap)}</div>`;
        $("#gcheck").remove();
      };
    } catch (e) { $("#genOut").innerHTML = `<p style="color:var(--bad)">${esc(e.message)}</p>`; }
  };
});

route("/revision", async () => {
  const [docs, marks] = await Promise.all([api("/api/revision"), api("/api/bookmarks")]);
  app.innerHTML = `<h1>Revision Center</h1><div class="grid">${docs.map(d => `<a href="#/revision/${d.name}" style="text-decoration:none;color:inherit"><div class="card"><strong>${esc(d.title)}</strong></div></a>`).join("")}</div>
    <h2>Your bookmarks</h2>${marks.length ? `<ul>${marks.map(b => `<li>${b.kind === "lesson" ? `<a href="#/lesson/${esc(b.ref)}">Lesson: ${esc(b.ref)}</a>` : `<a href="#/q/${esc(b.ref)}">Question ${esc(b.ref)}</a>`}</li>`).join("")}</ul>` : `<p class="muted">Bookmark lessons and questions to collect them here.</p>`}`;
});
route("/revision/([\\w-]+)", async name => {
  const d = await api(`/api/revision/${name}`);
  app.innerHTML = `<p class="small"><a href="#/revision">← Revision Center</a></p><div class="card lesson-body">${d.html}</div>`;
});
route("/q/([\\w-]+)", async qid => {
  const q = await api(`/api/questions/${qid}`);
  app.innerHTML = `<p class="small"><a href="#/revision">← Revision Center</a></p>${questionHTML(q, null)}`;
  const el = $(".q");
  if (q.last_attempt) showReview(el, q, q.last_attempt.selected, q.last_attempt.is_correct); else wireInstantCheck(el, q, "practice");
});

route("/analytics", async () => {
  const d = await api("/api/analytics/dashboard");
  app.innerHTML = `<h1>Performance analytics</h1>
    <div class="card"><h2 style="margin-top:0">Recent accuracy by domain</h2>${barChart(d.domains.map(x => ({ label: "D" + x.id, value: x.accuracy })))}
      <p class="small muted">Based on your most recent 200 answers. Domains with fewer than 8 answers are not used for readiness.</p></div>
    <div class="card"><h2 style="margin-top:0">Study minutes — last 14 days</h2>${barChart(d.study_last14.map(x => ({ label: x.date.slice(5), value: x.minutes, color: "#475569" })), { max: Math.max(30, ...d.study_last14.map(x => x.minutes)), fmt: v => v })}</div>
    <div class="card"><h2 style="margin-top:0">Daily question accuracy</h2>${d.quiz_history.length ? barChart(d.quiz_history.slice(-14).map(x => ({ label: x.date.slice(5), value: x.correct / x.total }))) : `<p class="muted">No answers yet.</p>`}</div>
    <div class="card"><h2 style="margin-top:0">Mock exam history</h2>${d.mocks.length ? barChart(d.mocks.map(m => ({ label: "#" + m.id, value: m.percent, color: "#15803d" }))) +
      `<table><tr><th>Attempt</th><th>Exam</th><th>Date</th><th>Raw score</th></tr>${d.mocks.map(m => `<tr><td><a href="#/exam-result/${m.id}">#${m.id}</a></td><td>${esc(m.exam_key)}</td><td>${m.date}</td><td>${pct(m.percent)}</td></tr>`).join("")}</table>` : `<p class="muted">No mock exams submitted yet.</p>`}</div>
    <div class="card"><h2 style="margin-top:0">Readiness</h2><p><strong>${esc(d.readiness.label)}.</strong> ${esc(d.readiness.message)}</p></div>`;
});

route("/settings", async () => {
  const u = await api("/api/me");
  app.innerHTML = `<h1>Settings</h1><div class="card form"><label for="n">Name</label><input id="n" value="${esc(u.name)}">
    <label for="l">Experience level</label><select id="l">${["beginner", "intermediate", "advanced"].map(x => `<option ${u.experience_level === x ? "selected" : ""}>${x}</option>`).join("")}</select>
    <label for="m">Daily study minutes</label><input id="m" type="number" min="30" max="480" step="15" value="${u.daily_minutes}">
    <p class="small muted">The day plans scale their time blocks to this budget. The AI tutor adapts its explanations to your level.</p>
    <button class="primary" id="save">Save</button></div>`;
  $("#save").onclick = async () => {
    try { const r = await api("/api/me/settings", { method: "PUT", body: { name: $("#n").value, experience_level: $("#l").value, daily_minutes: +$("#m").value } }); setUser({ ...state.user, ...r }); toast("Saved"); }
    catch (e) { toast(e.message); }
  };
});

route("/admin", async () => {
  if (!state.user?.is_admin) { app.innerHTML = `<p>Admins only.</p>`; return; }
  const [cov, st, bp] = await Promise.all([api("/api/admin/coverage"), api("/api/admin/stats"), getBlueprint()]);
  app.innerHTML = `<h1>Admin: content management</h1>
    <div class="grid">${Object.entries(st).map(([k, v]) => `<div class="card stat"><div class="num">${v}</div><div class="lbl">${k.replace("_", " ")}</div></div>`).join("")}</div>
    <div class="card"><h2 style="margin-top:0">Coverage check</h2>${cov.problems.length ? `<ul>${cov.problems.map(p => `<li style="color:var(--bad)">${esc(p)}</li>`).join("")}</ul>` : `<p class="pill ok">All objectives covered · ${cov.total_questions} questions · ${cov.total_lessons} lessons</p>`}
      <table><tr><th>Objective</th><th>Lessons</th><th>Questions</th><th>Reviewed</th><th></th></tr>${cov.objectives.map(o => `<tr><td>${o.id} ${esc(o.title)}</td><td>${o.lessons.length}</td><td>${o.questions}</td><td>${o.last_reviewed}</td><td><button class="link" data-obj="${o.id}">Edit</button></td></tr>`).join("")}</table>
      <div class="row"><button id="reseed">Reload content files (keep admin edits)</button><button id="reseedF">Reload & overwrite admin edits</button></div></div>
    <div class="card"><h2 style="margin-top:0">Edit a lesson</h2><div class="row"><select id="ls" style="max-width:360px"></select><button id="lload">Load</button></div><div id="led"></div></div>
    <div class="card"><h2 style="margin-top:0">Edit / create a question</h2><div class="row"><input id="qid" placeholder="Question ID e.g. D1-001" style="max-width:220px"><button id="qload">Load</button><button id="qnew">New question</button></div><div id="qed"></div></div>
    <div class="card"><h2 style="margin-top:0">Domain weights</h2><p class="small muted">Update when the official guide changes. Mock exam quotas follow these weights.</p>
      ${bp.map(d => `<div class="row" style="margin:6px 0"><span style="min-width:260px">D${d.id} ${esc(d.name)}</span><input type="number" step="0.01" min="0.01" max="1" value="${d.weight}" data-w="${d.id}" style="max-width:100px"></div>`).join("")}
      <button id="saveW">Save weights</button></div>`;
  const lessons = await api("/api/lessons");
  $("#ls").innerHTML = lessons.map(l => `<option value="${l.slug}">Day ${l.day} · ${esc(l.title)}</option>`).join("");
  $("#lload").onclick = async () => {
    const l = await api(`/api/admin/lessons/${$("#ls").value}`);
    $("#led").innerHTML = `<label>Title</label><input id="lt" value="${esc(l.title)}"><label>Objectives (comma-separated)</label><input id="lo" value="${l.objectives.join(",")}">
      <label>Markdown (must keep the nine ## sections)</label><textarea id="lb" rows="22">${esc(l.body_md)}</textarea><button class="primary" id="lsave">Save lesson</button>`;
    $("#lsave").onclick = async () => { try { await api(`/api/admin/lessons/${l.slug}`, { method: "PUT", body: { title: $("#lt").value, objectives: $("#lo").value.split(",").map(s => s.trim()).filter(Boolean), body_md: $("#lb").value } }); toast("Lesson saved"); } catch (e) { toast(e.message); } };
  };
  const qEditor = (q, isNew) => {
    $("#qed").innerHTML = `<p class="small muted">Edit as JSON. Required: objective_id, difficulty, qtype, stem, options[{key,text,why}] (4+), correct[], explanation, trap.</p>
      <textarea id="qj" rows="22">${esc(JSON.stringify(q, null, 2))}</textarea><button class="primary" id="qsave">${isNew ? "Create" : "Save"} question</button>`;
    $("#qsave").onclick = async () => {
      try { const body = JSON.parse($("#qj").value); delete body.id; delete body.last_reviewed;
        const r = await api(isNew ? "/api/admin/questions" : `/api/admin/questions/${q.id}`, { method: isNew ? "POST" : "PUT", body }); toast(`Saved ${r.id}`); }
      catch (e) { toast(e.message); }
    };
  };
  $("#qload").onclick = async () => { try { qEditor(await api(`/api/admin/questions/${$("#qid").value.trim()}`), false); } catch (e) { toast(e.message); } };
  $("#qnew").onclick = () => qEditor({ objective_id: "1.1", difficulty: "medium", qtype: "single", scenario: "", stem: "", options: ["A", "B", "C", "D"].map(k => ({ key: k, text: "", why: "" })), correct: ["A"], explanation: "", trap: "", active: true }, true);
  $$("[data-obj]").forEach(b => b.onclick = async () => {
    const o = bp.flatMap(d => d.objectives).find(x => x.id === b.dataset.obj);
    const title = prompt(`Official task statement for ${o.id}:`, o.title);
    if (title) { await api(`/api/admin/objectives/${o.id}`, { method: "PUT", body: { title, knowledge: o.knowledge, skills: o.skills } }); state.blueprint = null; toast("Objective updated"); render(); }
  });
  $("#saveW").onclick = async () => {
    for (const inp of $$("[data-w]")) { const d = bp.find(x => x.id === +inp.dataset.w); await api(`/api/admin/domains/${d.id}`, { method: "PUT", body: { name: d.name, weight: +inp.value, summary: d.summary } }); }
    state.blueprint = null; toast("Weights saved");
  };
  const reseed = async force => { try { const r = await api(`/api/admin/reseed?force=${force}`, { method: "POST" }); toast("Reloaded: " + JSON.stringify(r.loaded)); state.blueprint = null; } catch (e) { toast(e.message); } };
  $("#reseed").onclick = () => reseed(false);
  $("#reseedF").onclick = () => confirm("Overwrite all admin edits with file content?") && reseed(true);
});

/* ---------- boot ---------- */
(async function boot() {
  if (state.token) { try { setUser(await api("/api/me")); } catch { logout(false); } } else setUser(null);
  render();
})();
