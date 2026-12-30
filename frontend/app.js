const state = {
  token: localStorage.getItem("qahub_token") || "",
  user: null,
  projects: [],
  projectId: Number(localStorage.getItem("qatestinghub_project")) || null,
  view: "readiness",
  aiDrafts: [],
};

const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function toast(msg, isErr = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = "toast" + (isErr ? " err" : "");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), 3500);
}

async function api(path, opts = {}) {
  const headers = opts.headers || {};
  if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.json);
  }
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && path !== "/api/auth/login") logout();
    throw new Error(data.detail || `HTTP ${res.status}`);
  }
  return data;
}

function openModal(title, html) {
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = html;
  $("#modal-backdrop").classList.remove("hidden");
}
function closeModal() { $("#modal-backdrop").classList.add("hidden"); }

function logout() {
  state.token = "";
  state.user = null;
  localStorage.removeItem("qahub_token");
  $("#app-shell").classList.add("hidden");
  $("#auth-screen").classList.remove("hidden");
}

async function bootApp() {
  if (!state.token) return logout();
  try {
    state.user = await api("/api/auth/me");
    $("#auth-screen").classList.add("hidden");
    $("#app-shell").classList.remove("hidden");
    $("#user-label").textContent = `${state.user.full_name} (${state.user.role})`;
    $("#nav-admin").classList.toggle("hidden", state.user.role !== "admin");
    await refreshProjects();
    renderView();
  } catch (e) {
    logout();
  }
}

async function refreshProjects() {
  state.projects = await api("/api/projects");
  const sel = $("#project-select");
  if (!state.projects.length) {
    state.projectId = null;
    sel.innerHTML = `<option value="">No projects yet</option>`;
    return;
  }
  if (!state.projects.some((p) => p.id === state.projectId)) {
    state.projectId = state.projects[0].id;
    localStorage.setItem("qahub_project", state.projectId);
  }
  sel.innerHTML = state.projects.map((p) => `<option value="${p.id}" ${p.id === state.projectId ? "selected" : ""}>${esc(p.name)}</option>`).join("");
}

function requireProjectHtml() {
  return `<div class="card"><h3>Create your first project</h3><p class="muted">Click <strong>+ New Project</strong> in the sidebar to start tracking suites, load tests, PSTs, automation, InfoSec checks, and release readiness.</p></div>`;
}

async function renderView() {
  const root = $("#view-root");
  document.querySelectorAll("#nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === state.view));
  if (state.view === "admin") return renderAdmin(root);
  if (state.view === "projects") return renderProjects(root);
  if (!state.projectId) { root.innerHTML = requireProjectHtml(); return; }
  const handlers = {
    readiness: renderReadiness, suites: renderSuites, ai: renderAI,
    load: renderLoad, pst: renderPST, automation: renderAutomation, infosec: renderInfoSec,
  };
  try { await handlers[state.view](root); } catch (e) { root.innerHTML = `<div class="card error-text">${esc(e.message)}</div>`; }
}

async function renderReadiness(root) {
  const r = await api(`/api/projects/${state.projectId}/readiness`);
  const cls = r.verdict === "GO" ? "GO" : r.verdict === "NO-GO" ? "NO-GO" : "CONDITIONAL";
  const mt = r.signals.manual_tests, lt = r.signals.load_test, pst = r.signals.pst, auto = r.signals.automation, sec = r.signals.infosec;
  root.innerHTML = `
    <div class="verdict ${cls}">
      <div>
        <div class="muted">RELEASE VERDICT</div>
        <h1 style="margin:4px 0">${esc(r.verdict)}</h1>
        <div>${esc(r.summary)}</div>
      </div>
      <div style="text-align:right"><div class="muted">Readiness Score</div><h1 style="margin:4px 0">${r.score}/100</h1></div>
    </div>
    <div class="grid-5">
      <div class="card"><div class="muted">Manual Suites</div><div>Smoke: <b>${mt.smoke.status === "missing" ? "—" : mt.smoke.pass_rate + "%"}</b></div><div>Sanity: <b>${mt.sanity.status === "missing" ? "—" : mt.sanity.pass_rate + "%"}</b></div><div>Regression: <b>${mt.regression.status === "missing" ? "—" : mt.regression.pass_rate + "%"}</b></div></div>
      <div class="card"><div class="muted">Load Test (≤250 VU)</div><h2>${lt.status === "missing" ? "Not run" : lt.status.toUpperCase()}</h2><div class="muted">${lt.status === "missing" ? "" : `${lt.virtual_users} VUs · p95 ${lt.p95_ms}ms · err ${lt.error_rate_pct}%`}</div></div>
      <div class="card"><div class="muted">Open PST Tickets</div><h2>${pst.open_total}</h2><div class="muted">Critical: ${pst.open_critical} · High: ${pst.open_high}</div></div>
      <div class="card"><div class="muted">Automation</div><h2>${auto.status === "missing" ? "No data" : auto.avg_pass_rate + "%"}</h2><div class="muted">${auto.frameworks.length} framework(s)</div></div>
      <div class="card"><div class="muted">InfoSec (37 Checks)</div><h2>${sec.completion_pct}%</h2><div class="muted">Failed: ${sec.failed} · Pending: ${sec.pending}</div></div>
    </div>
    <div class="grid-2" style="margin-top:16px">
      <div class="card"><h3>Blockers (NO-GO)</h3>${r.blockers.length ? `<ul>${r.blockers.map((b) => `<li class="error-text">${esc(b)}</li>`).join("")}</ul>` : `<p class="muted">Zero blockers.</p>`}</div>
      <div class="card"><h3>Warnings / PM Risks</h3>${r.warnings.length ? `<ul>${r.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : `<p class="muted">No open warnings.</p>`}</div>
    </div>`;
}

async function renderSuites(root) {
  const [suites, runs] = await Promise.all([
    api(`/api/projects/${state.projectId}/suites`),
    api(`/api/projects/${state.projectId}/runs`),
  ]);
  root.innerHTML = `
    <div class="row" style="justify-content:space-between;margin-bottom:12px"><h2>Test Suites & Runs</h2><button id="add-suite" class="btn primary">+ New Suite</button></div>
    <div class="card"><h3>Suites</h3>
      <table><thead><tr><th>Name</th><th>Type</th><th>Cases</th><th>Actions</th></tr></thead><tbody>
      ${suites.map((s) => `<tr><td>${esc(s.name)}</td><td><span class="badge">${esc(s.suite_type)}</span></td><td>${s.case_count}</td>
        <td class="row"><button class="btn small" data-cases="${s.id}">Cases</button><button class="btn small primary" data-run="${s.id}">Start Run</button><button class="btn small danger" data-delsuite="${s.id}">Del</button></td></tr>`).join("") || `<tr><td colspan="4" class="muted">No suites yet.</td></tr>`}
      </tbody></table></div>
    <div class="card"><h3>Test Runs</h3>
      <table><thead><tr><th>Run</th><th>Suite</th><th>Env</th><th>Pass/Fail/Pending</th><th>Action</th></tr></thead><tbody>
      ${runs.map((r) => `<tr><td>${esc(r.name)}</td><td>${esc(r.suite_name)} (${esc(r.suite_type)})</td><td>${esc(r.environment)}</td>
        <td><span class="badge green">${r.passed} P</span> <span class="badge red">${r.failed} F</span> <span class="badge">${r.pending} ?</span></td>
        <td><button class="btn small primary" data-openrun="${r.id}">Execute / Raise Bug</button></td></tr>`).join("") || `<tr><td colspan="5" class="muted">No runs yet.</td></tr>`}
      </tbody></table></div>`;

  $("#add-suite").onclick = () => {
    openModal("New Test Suite", `<form id="f-suite"><label>Name<input name="name" required/></label>
      <label>Type<select name="suite_type"><option value="smoke">smoke</option><option value="sanity">sanity</option><option value="regression">regression</option></select></label>
      <label>Description<textarea name="description"></textarea></label><button class="btn primary">Create</button></form>`);
    $("#f-suite").onsubmit = async (e) => {
      e.preventDefault();
      await api(`/api/projects/${state.projectId}/suites`, { method: "POST", json: Object.fromEntries(new FormData(e.target)) });
      closeModal(); toast("Suite created"); renderSuites(root);
    };
  };
  root.querySelectorAll("[data-delsuite]").forEach((b) => b.onclick = async () => { await api(`/api/suites/${b.dataset.delsuite}`, { method: "DELETE" }); renderSuites(root); });
  root.querySelectorAll("[data-run]").forEach((b) => b.onclick = () => {
    openModal("Start Test Run", `<form id="f-run"><label>Run Name<input name="name" required placeholder="Release 1.4 Smoke"/></label>
      <label>Environment<input name="environment" value="staging"/></label><button class="btn primary">Start</button></form>`);
    $("#f-run").onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target));
      await api(`/api/projects/${state.projectId}/runs`, { method: "POST", json: { suite_id: Number(b.dataset.run), ...fd } });
      closeModal(); toast("Run started"); renderSuites(root);
    };
  });
  root.querySelectorAll("[data-cases]").forEach((b) => b.onclick = () => openCasesModal(Number(b.dataset.cases)));
  root.querySelectorAll("[data-openrun]").forEach((b) => b.onclick = () => openRunModal(Number(b.dataset.openrun)));
}

async function openCasesModal(suiteId) {
  const cases = await api(`/api/suites/${suiteId}/cases`);
  openModal("Suite Test Cases", `
    <form id="f-case" class="card"><label>Title<input name="title" required/></label>
      <label>Steps<textarea name="steps"></textarea></label>
      <label>Expected Result<input name="expected_result"/></label>
      <label>Priority<select name="priority"><option>critical</option><option>high</option><option selected>medium</option><option>low</option></select></label>
      <button class="btn primary small">Add Test Case</button></form>
    <table><thead><tr><th>Title</th><th>Priority</th><th>Source</th><th></th></tr></thead><tbody>
      ${cases.map((c) => `<tr><td><b>${esc(c.title)}</b><div class="muted">${esc(c.expected_result)}</div></td><td>${esc(c.priority)}</td><td>${esc(c.source)}</td><td><button class="btn small danger" data-dc="${c.id}">Del</button></td></tr>`).join("")}
    </tbody></table>`);
  $("#f-case").onsubmit = async (e) => {
    e.preventDefault();
    await api(`/api/suites/${suiteId}/cases`, { method: "POST", json: Object.fromEntries(new FormData(e.target)) });
    openCasesModal(suiteId);
  };
  $("#modal-body").querySelectorAll("[data-dc]").forEach((btn) => btn.onclick = async () => { await api(`/api/cases/${btn.dataset.dc}`, { method: "DELETE" }); openCasesModal(suiteId); });
}

async function openRunModal(runId) {
  const results = await api(`/api/runs/${runId}/results`);
  openModal("Execute Run & Raise GitHub Bugs", `<table><thead><tr><th>Test Case</th><th>Status</th><th>Notes</th><th>Bug</th></tr></thead><tbody>
    ${results.map((r) => `<tr><td><b>${esc(r.title)}</b><div class="muted">${esc(r.expected_result)}</div></td>
      <td><select data-st="${r.id}">${["pending", "pass", "fail", "blocked", "skipped"].map((s) => `<option ${r.status === s ? "selected" : ""}>${s}</option>`).join("")}</select></td>
      <td><input data-nt="${r.id}" value="${esc(r.notes)}" placeholder="Actual result"/></td>
      <td>${r.issue_url ? `<a href="${esc(r.issue_url)}" target="_blank">#${r.issue_number}</a>` : `<button class="btn small danger" data-bug="${r.id}" data-title="${esc(r.title)}">Raise Bug</button>`}</td></tr>`).join("")}
  </tbody></table>`);
  $("#modal-body").querySelectorAll("[data-st]").forEach((sel) => sel.onchange = async () => {
    const id = sel.dataset.st;
    const notes = $("#modal-body").querySelector(`[data-nt="${id}"]`).value;
    await api(`/api/results/${id}`, { method: "PUT", json: { status: sel.value, notes } });
    toast("Saved result");
  });
  $("#modal-body").querySelectorAll("[data-bug]").forEach((btn) => btn.onclick = async () => {
    const id = btn.dataset.bug;
    const notes = $("#modal-body").querySelector(`[data-nt="${id}"]`).value;
    try {
      await api(`/api/results/${id}`, { method: "PUT", json: { status: "fail", notes } });
      const issue = await api(`/api/results/${id}/raise-bug`, {
        method: "POST",
        json: { title: `QA Failure: ${btn.dataset.title}`, body: notes || "Failed during QA Hub execution.", severity: "high", labels: ["bug", "qa-hub"] },
      });
      toast(`Created GitHub Issue #${issue.issue_number}`);
      openRunModal(runId);
    } catch (e) { toast(e.message, true); }
  });
}

async function renderAI(root) {
  const suites = await api(`/api/projects/${state.projectId}/suites`);
  root.innerHTML = `<h2>AI Test Case Generator</h2>
    <div class="card"><form id="f-ai">
      <label>Paste BRD or User Stories<textarea name="requirements" required placeholder="As a user, I want to reset my password via email..."></textarea></label>
      <div class="row"><label style="flex:1">Draft Count<input name="count" type="number" min="1" max="20" value="6"/></label>
      <button class="btn primary">Generate Drafts</button></div></form></div>
    <div id="ai-drafts"></div>`;
  const paintDrafts = () => {
    const el = $("#ai-drafts");
    if (!state.aiDrafts.length) { el.innerHTML = ""; return; }
    el.innerHTML = `<div class="card"><div class="row" style="justify-content:space-between;margin-bottom:8px">
      <h3>Review & Edit Drafts (${state.aiDrafts.length})</h3>
      <div class="row"><select id="ai-suite" style="width:200px">${suites.map((s) => `<option value="${s.id}">${esc(s.name)} (${esc(s.suite_type)})</option>`).join("")}</select>
      <button id="ai-save" class="btn primary">Approve & Save Selected</button></div></div>
      ${state.aiDrafts.map((d, i) => `<div class="card"><label class="row"><input type="checkbox" data-chk="${i}" checked style="width:auto"/> <b>Draft #${i + 1}</b></label>
        <label>Title<input data-f="title" data-i="${i}" value="${esc(d.title)}"/></label>
        <label>Steps<textarea data-f="steps" data-i="${i}">${esc(d.steps)}</textarea></label>
        <label>Expected<input data-f="expected_result" data-i="${i}" value="${esc(d.expected_result)}"/></label>
        <label>Priority<select data-f="priority" data-i="${i}">${["critical", "high", "medium", "low"].map((p) => `<option ${d.priority === p ? "selected" : ""}>${p}</option>`).join("")}</select></label></div>`).join("")}
    </div>`;
    $("#ai-save").onclick = async () => {
      const suiteId = $("#ai-suite").value;
      if (!suiteId) return toast("Create a test suite first", true);
      const selected = [];
      state.aiDrafts.forEach((d, i) => {
        if (!el.querySelector(`[data-chk="${i}"]`).checked) return;
        selected.push({
          ...d,
          title: el.querySelector(`[data-f="title"][data-i="${i}"]`).value,
          steps: el.querySelector(`[data-f="steps"][data-i="${i}"]`).value,
          expected_result: el.querySelector(`[data-f="expected_result"][data-i="${i}"]`).value,
          priority: el.querySelector(`[data-f="priority"][data-i="${i}"]`).value,
          source: "ai",
        });
      });
      await api(`/api/suites/${suiteId}/cases/bulk`, { method: "POST", json: selected });
      state.aiDrafts = [];
      toast(`Saved ${selected.length} approved test case(s)`);
      paintDrafts();
    };
  };
  paintDrafts();
  $("#f-ai").onsubmit = async (e) => {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    toast("Generating test cases...");
    const res = await api(`/api/projects/${state.projectId}/ai/generate`, { method: "POST", json: { requirements: fd.requirements, count: Number(fd.count) } });
    state.aiDrafts = res.drafts;
    paintDrafts();
  };
}

async function renderLoad(root) {
  const runs = await api(`/api/projects/${state.projectId}/load-tests`);
  root.innerHTML = `<h2>API Load Testing (up to 250 Virtual Users)</h2>
    <div class="card"><p class="muted">Only test endpoints you own or are authorized to load-test.</p>
      <form id="f-lt" class="grid-2">
        <label>Target URL<input name="target_url" required placeholder="http://127.0.0.1:8765/api/health"/></label>
        <label>Method<select name="http_method"><option>GET</option><option>POST</option><option>PUT</option><option>DELETE</option></select></label>
        <label>Virtual Users (1–250)<input name="virtual_users" type="number" min="1" max="250" value="50" required/></label>
        <label>Duration (sec, 1–120)<input name="duration_seconds" type="number" min="1" max="120" value="10" required/></label>
        <label>Max Error Rate (%)<input name="max_error_rate_pct" type="number" step="0.1" value="1.0"/></label>
        <label>Max p95 Latency (ms)<input name="max_p95_ms" type="number" value="1000"/></label>
        <div><button class="btn primary">Run Load Test</button></div>
      </form></div>
    <div class="card"><h3>History</h3>
      <table><thead><tr><th>Verdict</th><th>URL</th><th>VUs</th><th>Reqs</th><th>RPS</th><th>Err%</th><th>p50 / p95 / p99 (ms)</th></tr></thead><tbody>
      ${runs.map((t) => `<tr><td><span class="badge ${t.passed ? "green" : "red"}">${t.passed ? "PASS" : "FAIL"}</span></td><td>${esc(t.target_url)}</td><td>${t.virtual_users}</td><td>${t.total_requests}</td><td>${t.rps}</td><td>${t.error_rate_pct}%</td><td>${t.p50_ms} / ${t.p95_ms} / ${t.p99_ms}</td></tr>`).join("") || `<tr><td colspan="7" class="muted">No load tests yet.</td></tr>`}
      </tbody></table></div>`;
  $("#f-lt").onsubmit = async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.target));
    toast("Running load test...");
    await api(`/api/projects/${state.projectId}/load-tests`, {
      method: "POST",
      json: { target_url: f.target_url, http_method: f.http_method, virtual_users: Number(f.virtual_users), duration_seconds: Number(f.duration_seconds), max_error_rate_pct: Number(f.max_error_rate_pct), max_p95_ms: Number(f.max_p95_ms) },
    });
    toast("Load test completed");
    renderLoad(root);
  };
}

async function renderPST(root) {
  const issues = await api(`/api/projects/${state.projectId}/pst`);
  root.innerHTML = `<div class="row" style="justify-content:space-between;margin-bottom:12px"><h2>Production Support Tickets (PST)</h2><button id="sync-pst" class="btn primary">Sync from GitHub</button></div>
    <div class="card"><table><thead><tr><th>#</th><th>Title</th><th>State</th><th>Severity</th><th>Project Status</th><th>Assignee</th></tr></thead><tbody>
    ${issues.map((i) => `<tr><td><a href="${esc(i.html_url)}" target="_blank">#${i.issue_number}</a></td><td>${esc(i.title)}</td>
      <td><span class="badge ${i.state === "open" ? "red" : "green"}">${esc(i.state)}</span></td><td>${esc(i.severity)}</td><td>${esc(i.project_status || "—")}</td><td>${esc(i.assignee || "—")}</td></tr>`).join("") || `<tr><td colspan="6" class="muted">No PST issues synced yet. Set GitHub repo & token, then click Sync.</td></tr>`}
    </tbody></table></div>`;
  $("#sync-pst").onclick = async () => {
    try {
      const r = await api(`/api/projects/${state.projectId}/pst/sync`, { method: "POST" });
      toast(`Synced ${r.synced_count} issue(s)`);
      renderPST(root);
    } catch (e) { toast(e.message, true); }
  };
}

async function renderAutomation(root) {
  const runs = await api(`/api/projects/${state.projectId}/automation`);
  root.innerHTML = `<h2>Automation Integration (Playwright, Selenium, Cypress, JUnit)</h2>
    <div class="card"><form id="f-auto" class="grid-2">
      <label>Framework<select name="framework"><option value="playwright">Playwright</option><option value="selenium">Selenium</option><option value="cypress">Cypress</option><option value="junit">JUnit</option></select></label>
      <label>Run Name<input name="run_name" required placeholder="Nightly CI #42"/></label>
      <label>Report File (JSON or JUnit XML)<input name="file" type="file" accept=".xml,.json" required/></label>
      <div><button class="btn primary">Ingest Report</button></div></form></div>
    <div class="card"><table><thead><tr><th>Framework</th><th>Run</th><th>Total</th><th>Pass / Fail / Skip</th><th>Rate</th><th>Details</th></tr></thead><tbody>
      ${runs.map((r) => `<tr><td><span class="badge">${esc(r.framework)}</span></td><td>${esc(r.run_name)}</td><td>${r.total_tests}</td>
        <td>${r.passed_tests} / ${r.failed_tests} / ${r.skipped_tests}</td><td>${r.pass_rate_pct}%</td>
        <td><button class="btn small" data-auto="${r.id}">Inspect</button></td></tr>`).join("") || `<tr><td colspan="6" class="muted">No automation runs imported yet.</td></tr>`}
    </tbody></table></div>`;
  $("#f-auto").onsubmit = async (e) => {
    e.preventDefault();
    await api(`/api/projects/${state.projectId}/automation/ingest`, { method: "POST", body: new FormData(e.target) });
    toast("Automation results imported");
    renderAutomation(root);
  };
  root.querySelectorAll("[data-auto]").forEach((b) => b.onclick = async () => {
    const items = await api(`/api/automation/${b.dataset.auto}/results`);
    openModal("Automation Test Results", `<table><thead><tr><th>Suite</th><th>Test</th><th>Status</th><th>Error</th></tr></thead><tbody>
      ${items.map((x) => `<tr><td>${esc(x.suite_name)}</td><td>${esc(x.test_name)}</td><td><span class="badge ${x.status === "passed" ? "green" : x.status === "failed" ? "red" : ""}">${esc(x.status)}</span></td><td class="muted">${esc(x.error_message)}</td></tr>`).join("")}
    </tbody></table>`);
  });
}

async function renderInfoSec(root) {
  const checks = await api(`/api/projects/${state.projectId}/infosec`);
  const done = checks.filter((c) => c.status === "pass" || c.status === "na").length;
  const groups = [...new Set(checks.map((c) => c.category))];
  root.innerHTML = `<div class="row" style="justify-content:space-between;margin-bottom:12px"><h2>InfoSec Pre-Release Checklist</h2><span class="badge amber">${done} / ${checks.length} Completed</span></div>` +
    groups.map((g) => `<div class="card"><h3>${esc(g)}</h3><table><thead><tr><th>Code</th><th>Check</th><th>Sev</th><th>Status</th><th>Evidence / Notes</th></tr></thead><tbody>
      ${checks.filter((c) => c.category === g).map((c) => `<tr><td><b>${esc(c.code)}</b></td><td><b>${esc(c.title)}</b><div class="muted">${esc(c.description)}</div></td>
        <td>${esc(c.severity)}</td><td><select data-is="${c.id}">${["pending", "pass", "fail", "na"].map((s) => `<option ${c.status === s ? "selected" : ""}>${s}</option>`).join("")}</select></td>
        <td><input data-ise="${c.id}" value="${esc(c.evidence)}" placeholder="Link / ticket / note"/></td></tr>`).join("")}
    </tbody></table></div>`).join("");
  root.querySelectorAll("[data-is]").forEach((sel) => sel.onchange = async () => {
    const id = sel.dataset.is;
    const evidence = root.querySelector(`[data-ise="${id}"]`).value;
    await api(`/api/projects/${state.projectId}/infosec/${id}`, { method: "PUT", json: { status: sel.value, evidence } });
    toast("InfoSec check updated");
  });
  root.querySelectorAll("[data-ise]").forEach((inp) => inp.onchange = async () => {
    const id = inp.dataset.ise;
    const status = root.querySelector(`[data-is="${id}"]`).value;
    await api(`/api/projects/${state.projectId}/infosec/${id}`, { method: "PUT", json: { status, evidence: inp.value } });
    toast("Evidence saved");
  });
}

async function renderProjects(root) {
  await refreshProjects();
  root.innerHTML = `<h2>Projects & GitHub Settings</h2><div class="card"><table><thead><tr><th>Name</th><th>Owner</th><th>GitHub Repo</th><th>PST Label</th><th>Actions</th></tr></thead><tbody>
    ${state.projects.map((p) => `<tr><td><b>${esc(p.name)}</b><div class="muted">${esc(p.description)}</div></td><td>${esc(p.owner_email)}</td><td>${esc(p.github_repo || "—")}</td><td>${esc(p.pst_label)}</td>
      <td class="row"><button class="btn small" data-ep="${p.id}">Edit</button><button class="btn small danger" data-dp="${p.id}">Delete</button></td></tr>`).join("") || `<tr><td colspan="5" class="muted">No projects.</td></tr>`}
  </tbody></table></div>`;
  root.querySelectorAll("[data-dp]").forEach((b) => b.onclick = async () => { await api(`/api/projects/${b.dataset.dp}`, { method: "DELETE" }); await refreshProjects(); renderProjects(root); });
  root.querySelectorAll("[data-ep]").forEach((b) => b.onclick = () => openProjectModal(state.projects.find((p) => p.id === Number(b.dataset.ep))));
}

function openProjectModal(existing = null) {
  openModal(existing ? "Edit Project" : "New Project", `<form id="f-proj">
    <label>Name<input name="name" required value="${esc(existing?.name)}"/></label>
    <label>Description<textarea name="description">${esc(existing?.description)}</textarea></label>
    <label>GitHub Repo (owner/repo)<input name="github_repo" placeholder="octocat/hello-world" value="${esc(existing?.github_repo)}"/></label>
    <label>GitHub Project v2 Node ID (optional, PVT_...)<input name="github_project_node_id" value="${esc(existing?.github_project_node_id)}"/></label>
    <label>PST Issue Label<input name="pst_label" value="${esc(existing?.pst_label || "production")}"/></label>
    <button class="btn primary">Save</button></form>`);
  $("#f-proj").onsubmit = async (e) => {
    e.preventDefault();
    const json = Object.fromEntries(new FormData(e.target));
    const saved = existing
      ? await api(`/api/projects/${existing.id}`, { method: "PUT", json })
      : await api("/api/projects", { method: "POST", json });
    state.projectId = saved.id;
    localStorage.setItem("qahub_project", saved.id);
    closeModal(); toast("Project saved");
    await refreshProjects(); renderView();
  };
}

async function renderAdmin(root) {
  const users = await api("/api/admin/users");
  root.innerHTML = `<h2>Admin — Registered Accounts</h2><div class="card"><table><thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Created</th></tr></thead><tbody>
    ${users.map((u) => `<tr><td>${u.id}</td><td>${esc(u.full_name)}</td><td>${esc(u.email)}</td><td><span class="badge">${esc(u.role)}</span></td><td>${esc(u.created_at)}</td></tr>`).join("")}
  </tbody></table></div>`;
}

// Wire events
$("#tab-login").onclick = () => { $("#tab-login").classList.add("active"); $("#tab-register").classList.remove("active"); $("#login-form").classList.remove("hidden"); $("#register-form").classList.add("hidden"); $("#auth-error").textContent = ""; };
$("#tab-register").onclick = () => { $("#tab-register").classList.add("active"); $("#tab-login").classList.remove("active"); $("#register-form").classList.remove("hidden"); $("#login-form").classList.add("hidden"); $("#auth-error").textContent = ""; };
$("#reg-role").onchange = (e) => $("#invite-wrap").classList.toggle("hidden", e.target.value !== "admin");
$("#login-form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/auth/login", { method: "POST", json: Object.fromEntries(new FormData(e.target)) });
    state.token = r.access_token; localStorage.setItem("qahub_token", state.token); bootApp();
  } catch (err) { $("#auth-error").textContent = err.message; }
};
$("#register-form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api("/api/auth/register", { method: "POST", json: Object.fromEntries(new FormData(e.target)) });
    state.token = r.access_token; localStorage.setItem("qahub_token", state.token); bootApp();
  } catch (err) { $("#auth-error").textContent = err.message; }
};
$("#logout-btn").onclick = logout;
$("#new-project-btn").onclick = () => openProjectModal();
$("#modal-close").onclick = closeModal;
$("#project-select").onchange = (e) => { state.projectId = Number(e.target.value); localStorage.setItem("qahub_project", state.projectId); renderView(); };
document.querySelectorAll("#nav button").forEach((b) => b.onclick = () => { state.view = b.dataset.view; renderView(); });

bootApp();