/* MSP Command Center — Offline-ready Vanilla JS Frontend */
(() => {
  const state = {
    view: "overview",
    activeClientId: null,
    activeTab: "iam",
    summary: null,
    clients: [],
    tools: [],
    jobs: [],
    selectedJobId: null,
    clientDetail: null,
    selectedIamNodeId: null,
    search: "",
    pollTimer: null,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function esc(val) {
    return String(val ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function toast(msg) {
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    $("#toast-container").appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...opts,
    });
    const text = await res.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { raw: text };
    }
    if (!res.ok) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return data;
  }

  function healthColor(score) {
    if (score >= 85) return "#10b981";
    if (score >= 65) return "#f59e0b";
    return "#ef4444";
  }

  function riskColor(risk) {
    if (risk === "critical") return "#ef4444";
    if (risk === "high") return "#f97316";
    if (risk === "medium") return "#f59e0b";
    return "#10b981";
  }

  async function loadAll() {
    const [summary, clientsRes, jobsRes] = await Promise.all([
      api("/api/summary"),
      api("/api/clients"),
      api("/api/jobs?limit=60"),
    ]);
    state.summary = summary;
    state.tools = summary.tools || [];
    state.clients = clientsRes.clients || [];
    state.jobs = jobsRes.jobs || [];

    if (state.view === "client" && state.activeClientId) {
      await loadClientDetail(state.activeClientId);
    }
    render();
    schedulePollIfActive();
  }

  async function loadClientDetail(clientId) {
    state.activeClientId = clientId;
    state.clientDetail = await api(`/api/clients/${encodeURIComponent(clientId)}`);
    const nodes = state.clientDetail.iam_graph?.nodes || [];
    if (nodes.length && !nodes.some((n) => n.id === state.selectedIamNodeId)) {
      state.selectedIamNodeId = nodes[0].id;
    }
  }

  function schedulePollIfActive() {
    if (state.pollTimer) {
      clearTimeout(state.pollTimer);
      state.pollTimer = null;
    }
    const hasActive = state.jobs.some((j) => j.status === "queued" || j.status === "running");
    if (hasActive) {
      state.pollTimer = setTimeout(() => loadAll().catch(() => {}), 900);
    }
  }

  function setView(view, clientId = null) {
    state.view = view;
    if (clientId) state.activeClientId = clientId;
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    $$(".view").forEach((v) => v.classList.remove("active"));
    $(`#view-${view}`).classList.add("active");

    if (view === "overview") {
      $("#page-title").textContent = "Operations Overview";
      $("#page-subtitle").textContent =
        "Multi-client health, live tool execution, IAM blast-radius, and cutover readiness";
    } else if (view === "runner") {
      $("#page-title").textContent = "MSP Tool Runner";
      $("#page-subtitle").textContent =
        "Execute local CLI modules or built-in adapters asynchronously";
    } else if (view === "jobs") {
      $("#page-title").textContent = "Execution Job Queue";
      $("#page-subtitle").textContent =
        "Live stdout, stderr, and structured JSON results stored in SQLite";
    } else if (view === "client") {
      $("#page-title").textContent = state.clientDetail?.client?.name || "Client Detail";
      $("#page-subtitle").textContent = state.clientDetail?.client?.domain || "";
    }
    render();
  }

  function renderSidebarClients() {
    const wrap = $("#sidebar-clients");
    wrap.innerHTML = state.clients
      .map((c) => {
        const active = state.view === "client" && state.activeClientId === c.id ? "active" : "";
        return `<button class="client-nav-item ${active}" data-client="${esc(c.id)}">
          <span>${esc(c.name)}</span>
          <span class="badge badge-${esc(c.status)}">${c.health_score}</span>
        </button>`;
      })
      .join("");

    wrap.querySelectorAll(".client-nav-item").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await loadClientDetail(btn.dataset.client);
        setView("client", btn.dataset.client);
      });
    });
  }

  function renderOverview() {
    const s = state.summary;
    if (!s) return;

    const cutTotal =
      s.cutover_counts.pass + s.cutover_counts.warn + s.cutover_counts.fail + s.cutover_counts.pending;
    const jobTotal =
      s.job_counts.succeeded + s.job_counts.failed + s.job_counts.running + s.job_counts.queued;

    $("#kpi-grid").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Managed Clients</div>
        <div class="kpi-val">${s.total_clients}</div>
        <div class="kpi-sub">${s.healthy_clients} healthy &bull; ${s.degraded_clients} degraded &bull; ${s.critical_clients} critical</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Fleet Avg Health</div>
        <div class="kpi-val" style="color:${healthColor(s.avg_health_score)}">${s.avg_health_score}/100</div>
        <div class="kpi-sub">Computed from cutover, IAM &amp; jobs</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Tool Executions</div>
        <div class="kpi-val">${jobTotal}</div>
        <div class="kpi-sub">${s.job_counts.succeeded} succeeded &bull; ${s.job_counts.failed} failed</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Cutover Checks</div>
        <div class="kpi-val">${s.cutover_counts.pass}/${cutTotal}</div>
        <div class="kpi-sub">${s.cutover_counts.warn} warn &bull; ${s.cutover_counts.fail} fail</div>
      </div>
    `;

    const q = state.search.toLowerCase();
    const filteredClients = state.clients.filter(
      (c) =>
        !q ||
        c.name.toLowerCase().includes(q) ||
        c.domain.toLowerCase().includes(q) ||
        (c.tags || []).some((t) => t.toLowerCase().includes(q))
    );

    $("#client-grid").innerHTML = filteredClients
      .map(
        (c) => `
      <div class="client-card" data-client="${esc(c.id)}">
        <div class="client-card-top">
          <div>
            <div class="client-name">${esc(c.name)}</div>
            <div class="client-domain">${esc(c.domain)}</div>
          </div>
          <span class="badge badge-${esc(c.status)}">${c.health_score}/100</span>
        </div>
        <div class="health-bar-bg">
          <div class="health-bar-fill" style="width:${c.health_score}%;background:${healthColor(c.health_score)}"></div>
        </div>
        <div class="muted" style="font-size:12px;">
          Tier: <strong>${esc(c.tier)}</strong> &bull; Jobs: ${c.job_count || 0} &bull; Failed Checks: ${c.failed_cutover_checks || 0}
        </div>
        <div class="tag-row">
          ${(c.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join("")}
        </div>
      </div>`
      )
      .join("");

    $$("#client-grid .client-card").forEach((card) => {
      card.addEventListener("click", async () => {
        await loadClientDetail(card.dataset.client);
        setView("client", card.dataset.client);
      });
    });

    const recent = (s.recent_jobs || []).slice(0, 8);
    $("#overview-jobs").innerHTML = renderJobsTableHTML(recent);
    bindJobRowClicks("#overview-jobs");
  }

  function renderJobsTableHTML(jobs) {
    if (!jobs.length) return `<div class="muted">No jobs match the current filter.</div>`;
    return `
      <table>
        <thead>
          <tr><th>Client</th><th>Tool</th><th>Mode</th><th>Status</th><th>Summary</th><th>Timestamp</th></tr>
        </thead>
        <tbody>
          ${jobs
            .map(
              (j) => `
            <tr class="clickable" data-job-id="${esc(j.id)}">
              <td><code>${esc(j.client_id)}</code></td>
              <td><strong>${esc(j.tool)}</strong></td>
              <td>${esc(j.mode)}</td>
              <td><span class="badge badge-${esc(j.status)}">${esc(j.status)}</span></td>
              <td>${esc(j.summary || j.command)}</td>
              <td class="muted">${esc(j.created_at)}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  function bindJobRowClicks(containerSel) {
    $$(containerSel + " tr[data-job-id]").forEach((row) => {
      row.addEventListener("click", () => {
        state.selectedJobId = row.dataset.jobId;
        setView("jobs");
      });
    });
  }

  function renderClientDetail() {
    const detail = state.clientDetail;
    if (!detail) return;
    const c = detail.client;

    $("#page-title").textContent = c.name;
    $("#page-subtitle").textContent = `${c.domain} • ${c.tier} • ${c.primary_contact || "No primary contact"}`;

    $("#client-header").innerHTML = `
      <div>
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <h2 style="margin:0;">${esc(c.name)}</h2>
          <span class="badge badge-${esc(c.status)}">${c.health_score}/100 (${esc(c.status)})</span>
          <span class="tag">${esc(c.tier)}</span>
        </div>
        <div class="muted" style="margin-top:6px;">${esc(c.notes || "No operational notes.")}</div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
        <select id="quick-tool-select">
          ${state.tools.map((t) => `<option value="${esc(t.id)}">${esc(t.id)}</option>`).join("")}
        </select>
        <button id="btn-quick-run" class="btn btn-primary">Run Tool</button>
        <a class="btn btn-secondary" href="/api/clients/${encodeURIComponent(c.id)}/report?format=html" target="_blank">HTML Report</a>
        <a class="btn btn-secondary" href="/api/clients/${encodeURIComponent(c.id)}/report?format=md" target="_blank">MD Report</a>
      </div>
    `;

    $("#btn-quick-run").addEventListener("click", async () => {
      const tool = $("#quick-tool-select").value;
      await triggerToolRun(c.id, tool, "");
    });

    $$(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === state.activeTab);
    });
    $$(".tab-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `tab-${state.activeTab}`);
    });

    renderIamTab(detail.iam_graph || { nodes: [], edges: [], blast_paths: [] });
    renderCutoverTab(c.id, detail.cutover_checks || []);
    $("#tab-client-jobs").innerHTML = `<div class="panel">${renderJobsTableHTML(detail.jobs || [])}</div>`;
    bindJobRowClicks("#tab-client-jobs");
  }

  function renderIamTab(graph) {
    const nodes = graph.nodes || [];
    const edges = graph.edges || [];
    const blastPaths = graph.blast_paths || [];

    if (!nodes.length) {
      $("#tab-iam").innerHTML = `<div class="panel muted">No IAM graph recorded yet. Run <code>iam-blast</code> to generate one.</div>`;
      return;
    }

    // Group nodes into 4 layered columns by tier (0..3)
    const tiers = [[], [], [], []];
    nodes.forEach((n) => {
      const t = Math.max(0, Math.min(3, Number(n.tier ?? 0)));
      tiers[t].push(n);
    });

    const width = 760;
    const height = 390;
    const colX = [30, 220, 410, 600];
    const nodeW = 148;
    const nodeH = 50;
    const pos = {};

    tiers.forEach((col, tIdx) => {
      const spacing = height / (col.length + 1);
      col.forEach((n, idx) => {
        pos[n.id] = {
          x: colX[tIdx],
          y: spacing * (idx + 1) - nodeH / 2,
          node: n,
        };
      });
    });

    const edgeSvg = edges
      .map((e) => {
        const s = pos[e.source];
        const d = pos[e.target];
        if (!s || !d) return "";
        const x1 = s.x + nodeW;
        const y1 = s.y + nodeH / 2;
        const x2 = d.x;
        const y2 = d.y + nodeH / 2;
        const mx = (x1 + x2) / 2;
        const stroke = e.critical ? "#ef4444" : "#475569";
        const sw = e.critical ? 2.5 : 1.5;
        const dash = e.critical ? "" : "stroke-dasharray='4 3'";
        return `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}"
          fill="none" stroke="${stroke}" stroke-width="${sw}" ${dash} opacity="0.9" />`;
      })
      .join("");

    const nodeSvg = Object.values(pos)
      .map(({ x, y, node }) => {
        const selected = node.id === state.selectedIamNodeId;
        const rc = riskColor(node.risk);
        return `
        <g class="iam-node" data-node-id="${esc(node.id)}">
          <rect x="${x}" y="${y}" width="${nodeW}" height="${nodeH}" rx="8"
            fill="#161f33" stroke="${selected ? "#ffffff" : rc}" stroke-width="${selected ? 2.5 : 1.6}" />
          <circle cx="${x + 12}" cy="${y + 16}" r="4.5" fill="${rc}" />
          <text x="${x + 22}" y="${y + 19}" fill="#f1f5f9" font-size="11.5" font-weight="700">${esc(node.label.slice(0, 18))}</text>
          <text x="${x + 12}" y="${y + 37}" fill="#94a3b8" font-size="10">${esc(node.type.toUpperCase())} &bull; ${esc(node.risk.toUpperCase())}</text>
        </g>`;
      })
      .join("");

    const selectedNode = nodes.find((n) => n.id === state.selectedIamNodeId) || nodes[0];
    const outgoing = edges.filter((e) => e.source === selectedNode.id);
    const incoming = edges.filter((e) => e.target === selectedNode.id);

    $("#tab-iam").innerHTML = `
      <div class="iam-layout">
        <div class="iam-canvas-wrap">
          <div style="display:flex;justify-content:space-between;margin-bottom:8px;font-size:12px;">
            <span class="muted">Tier 0: Principals &rarr; Tier 1: Groups &rarr; Tier 2: Roles &rarr; Tier 3: Apps/Resources</span>
            <span style="color:#f87171;">&#9473; Critical Blast Path</span>
          </div>
          <svg class="iam-svg" viewBox="0 0 ${width} ${height}">
            ${edgeSvg}
            ${nodeSvg}
          </svg>
        </div>
        <div class="panel">
          <h3 style="margin-top:0;">Node Inspector</h3>
          <div style="margin-bottom:8px;">
            <strong>${esc(selectedNode.label)}</strong>
            <span class="badge badge-${esc(selectedNode.risk)}" style="margin-left:6px;">${esc(selectedNode.risk)}</span>
          </div>
          <div class="muted" style="font-size:12px;margin-bottom:12px;">${esc(selectedNode.detail || "No details")}</div>
          <div style="font-size:12px;margin-bottom:10px;">
            <strong>Inbound (${incoming.length}):</strong> ${incoming.map((e) => esc(e.source)).join(", ") || "None"}<br/>
            <strong>Outbound (${outgoing.length}):</strong> ${outgoing.map((e) => esc(e.target)).join(", ") || "None"}
          </div>
          <hr style="border:none;border-top:1px solid var(--border);margin:12px 0;" />
          <h4 style="margin:0 0 8px 0;">Blast-Radius Paths</h4>
          ${blastPaths
            .map(
              (bp) => `
            <div style="margin-bottom:10px;font-size:12px;">
              <span class="badge badge-${esc(bp.severity)}">${esc(bp.severity)}</span>
              <div style="margin-top:4px;font-weight:600;">${esc(bp.title)}</div>
              <div class="muted" style="margin-top:2px;">${esc(bp.remediation)}</div>
            </div>`
            )
            .join("")}
        </div>
      </div>
    `;

    $$("#tab-iam .iam-node").forEach((g) => {
      g.addEventListener("click", () => {
        state.selectedIamNodeId = g.dataset.nodeId;
        renderIamTab(graph);
      });
    });
  }

  function renderCutoverTab(clientId, checks) {
    const phases = ["pre-flight", "dns-mx", "firewall-nat", "validation"];
    const byPhase = Object.fromEntries(phases.map((p) => [p, []]));
    checks.forEach((c) => {
      if (!byPhase[c.phase]) byPhase[c.phase] = [];
      byPhase[c.phase].push(c);
    });

    $("#tab-cutover").innerHTML = `
      <div class="cutover-phases">
        ${Object.entries(byPhase)
          .map(
            ([phase, items]) => `
          <div class="phase-col">
            <div class="phase-title">${esc(phase)} (${items.length})</div>
            ${
              items.length
                ? items
                    .map(
                      (chk) => `
                <div class="check-card">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                    <strong>${esc(chk.name)}</strong>
                    <span class="badge badge-${esc(chk.status)}">${esc(chk.status)}</span>
                  </div>
                  <div class="muted" style="font-size:12px;margin-top:4px;">
                    <code>${esc(chk.target)}</code> &bull; ${chk.latency_ms} ms
                  </div>
                  <div style="font-size:12px;margin-top:4px;">${esc(chk.detail)}</div>
                  <div class="check-actions">
                    <button class="btn btn-sm" data-chk="${esc(chk.id)}" data-status="pass">Pass</button>
                    <button class="btn btn-sm" data-chk="${esc(chk.id)}" data-status="warn">Warn</button>
                    <button class="btn btn-sm" data-chk="${esc(chk.id)}" data-status="fail">Fail</button>
                  </div>
                </div>`
                    )
                    .join("")
                : `<div class="muted" style="font-size:12px;">No checks in this phase.</div>`
            }
          </div>`
          )
          .join("")}
      </div>
    `;

    $$("#tab-cutover button[data-chk]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api(
            `/api/clients/${encodeURIComponent(clientId)}/cutover/${encodeURIComponent(btn.dataset.chk)}`,
            {
              method: "PATCH",
              body: JSON.stringify({ status: btn.dataset.status }),
            }
          );
          toast(`Updated check to ${btn.dataset.status.toUpperCase()}`);
          await loadAll();
        } catch (err) {
          toast(`Error: ${err.message}`);
        }
      });
    });
  }

  function renderToolRunner() {
    const select = $("#runner-client-select");
    const prev = select.value || state.activeClientId || state.clients[0]?.id || "";
    select.innerHTML = state.clients
      .map((c) => `<option value="${esc(c.id)}">${esc(c.name)} (${esc(c.domain)})</option>`)
      .join("");
    if (prev) select.value = prev;

    $("#tool-grid").innerHTML = state.tools
      .map(
        (t) => `
      <div class="tool-card">
        <div>
          <div class="tool-head">
            <strong>${esc(t.name)}</strong>
            <span class="tag">${t.cli_available ? "CLI on PATH" : "Built-in Adapter"}</span>
          </div>
          <div class="muted" style="font-size:12px;margin:6px 0;">${esc(t.description)}</div>
          <input class="tool-args-input" data-tool="${esc(t.id)}" value="${esc(t.default_args)}" style="width:100%;" />
        </div>
        <button class="btn btn-primary btn-run-tool" data-tool="${esc(t.id)}">Execute ${esc(t.id)}</button>
      </div>`
      )
      .join("");

    $$(".btn-run-tool").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const cid = $("#runner-client-select").value;
        const tool = btn.dataset.tool;
        const args = $(`.tool-args-input[data-tool="${tool}"]`)?.value || "";
        if (!cid) return toast("Create or select a client first.");
        await triggerToolRun(cid, tool, args);
      });
    });
  }

  function renderJobsView() {
    const statusFilter = $("#jobs-status-filter").value;
    const q = state.search.toLowerCase();
    const filtered = state.jobs.filter((j) => {
      if (statusFilter && j.status !== statusFilter) return false;
      if (q && !`${j.client_id} ${j.tool} ${j.summary}`.toLowerCase().includes(q)) return false;
      return true;
    });

    $("#jobs-table-wrap").innerHTML = renderJobsTableHTML(filtered);
    $$("#jobs-table-wrap tr[data-job-id]").forEach((row) => {
      row.addEventListener("click", () => {
        state.selectedJobId = row.dataset.jobId;
        renderJobInspector();
      });
    });

    if (!state.selectedJobId && filtered.length) {
      state.selectedJobId = filtered[0].id;
    }
    renderJobInspector();
  }

  function renderJobInspector() {
    const job = state.jobs.find((j) => j.id === state.selectedJobId);
    if (!job) {
      $("#job-inspector").innerHTML = `<div class="muted">Select a job to inspect output.</div>`;
      return;
    }
    $("#job-inspector").innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
        <strong>${esc(job.tool)} (${esc(job.client_id)})</strong>
        <span class="badge badge-${esc(job.status)}">${esc(job.status)}</span>
      </div>
      <div class="muted" style="font-size:12px;margin-bottom:10px;"><code>${esc(job.command)}</code></div>
      <div style="font-size:12px;font-weight:600;margin-bottom:4px;">STDOUT</div>
      <pre>${esc(job.stdout || "(empty)")}</pre>
      ${
        job.stderr
          ? `<div style="font-size:12px;font-weight:600;margin:10px 0 4px;color:#f87171;">STDERR</div><pre>${esc(job.stderr)}</pre>`
          : ""
      }
      <div style="font-size:12px;font-weight:600;margin:10px 0 4px;">Structured Result JSON</div>
      <pre>${esc(JSON.stringify(job.result || {}, null, 2))}</pre>
    `;
  }

  async function triggerToolRun(clientId, tool, args) {
    try {
      const res = await api("/api/jobs", {
        method: "POST",
        body: JSON.stringify({ client_id: clientId, tool, args }),
      });
      state.selectedJobId = res.job.id;
      toast(`Queued ${tool} for ${clientId}`);
      await loadAll();
    } catch (err) {
      toast(`Failed to run ${tool}: ${err.message}`);
    }
  }

  function render() {
    renderSidebarClients();
    if (state.view === "overview") renderOverview();
    if (state.view === "client") renderClientDetail();
    if (state.view === "runner") renderToolRunner();
    if (state.view === "jobs") renderJobsView();
  }

  // Event wiring
  $$(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.view));
  });
  $$("[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => setView(btn.dataset.jump));
  });
  $$(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeTab = btn.dataset.tab;
      renderClientDetail();
    });
  });

  $("#global-search").addEventListener("input", (e) => {
    state.search = e.target.value;
    render();
  });
  $("#jobs-status-filter").addEventListener("change", () => renderJobsView());
  $("#btn-refresh").addEventListener("click", () => loadAll().then(() => toast("Refreshed")));

  const openModal = () => $("#client-modal").classList.remove("hidden");
  const closeModal = () => $("#client-modal").classList.add("hidden");
  $("#btn-new-client").addEventListener("click", openModal);
  $("#btn-new-client-side").addEventListener("click", openModal);
  $("#modal-close").addEventListener("click", closeModal);
  $("#modal-cancel").addEventListener("click", closeModal);

  $("#new-client-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const tags = String(fd.get("tags") || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      const res = await api("/api/clients", {
        method: "POST",
        body: JSON.stringify({
          name: fd.get("name"),
          domain: fd.get("domain"),
          tier: fd.get("tier"),
          primary_contact: fd.get("primary_contact"),
          tags,
          notes: fd.get("notes"),
        }),
      });
      e.target.reset();
      closeModal();
      toast(`Created client ${res.client.name}`);
      await loadAll();
    } catch (err) {
      toast(`Error: ${err.message}`);
    }
  });

  loadAll().catch((err) => {
    $("#server-status-text").textContent = "Connection Error";
    toast(`Failed to load: ${err.message}`);
  });
})();
