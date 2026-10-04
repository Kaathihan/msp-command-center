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

  const SVG_NS = "http://www.w3.org/2000/svg";

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "className") {
        node.className = v;
      } else if (k === "textContent") {
        node.textContent = v;
      } else if (k === "value") {
        node.value = v;
      } else if (k === "style" && typeof v === "string") {
        node.setAttribute("style", v);
      } else if (k === "dataset" && typeof v === "object") {
        for (const [dk, dv] of Object.entries(v)) {
          node.dataset[dk] = dv;
        }
      } else if (k.startsWith("on") && typeof v === "function") {
        node.addEventListener(k.slice(2).toLowerCase(), v);
      } else {
        node.setAttribute(k, String(v));
      }
    }
    for (const child of children) {
      if (child === null || child === undefined || child === false) continue;
      if (typeof child === "string" || typeof child === "number") {
        node.appendChild(document.createTextNode(String(child)));
      } else {
        node.appendChild(child);
      }
    }
    return node;
  }

  function svgEl(tag, attrs = {}, ...children) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k.startsWith("on") && typeof v === "function") {
        node.addEventListener(k.slice(2).toLowerCase(), v);
      } else {
        node.setAttribute(k, String(v));
      }
    }
    for (const child of children) {
      if (child === null || child === undefined || child === false) continue;
      if (typeof child === "string" || typeof child === "number") {
        node.appendChild(document.createTextNode(String(child)));
      } else {
        node.appendChild(child);
      }
    }
    return node;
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
    wrap.replaceChildren(
      ...state.clients.map((c) => {
        const active = state.view === "client" && state.activeClientId === c.id ? "active" : "";
        return el(
          "button",
          {
            className: `client-nav-item ${active}`.trim(),
            dataset: { client: c.id },
            onClick: async () => {
              await loadClientDetail(c.id);
              setView("client", c.id);
            },
          },
          el("span", {}, c.name),
          el("span", { className: `badge badge-${c.status}` }, String(c.health_score))
        );
      })
    );
  }

  function renderOverview() {
    const s = state.summary;
    if (!s) return;

    const cutTotal =
      s.cutover_counts.pass + s.cutover_counts.warn + s.cutover_counts.fail + s.cutover_counts.pending;
    const jobTotal =
      s.job_counts.succeeded + s.job_counts.failed + s.job_counts.running + s.job_counts.queued;

    $("#kpi-grid").replaceChildren(
      el(
        "div",
        { className: "kpi-card" },
        el("div", { className: "kpi-label" }, "Managed Clients"),
        el("div", { className: "kpi-val" }, String(s.total_clients)),
        el(
          "div",
          { className: "kpi-sub" },
          `${s.healthy_clients} healthy \u2022 ${s.degraded_clients} degraded \u2022 ${s.critical_clients} critical`
        )
      ),
      el(
        "div",
        { className: "kpi-card" },
        el("div", { className: "kpi-label" }, "Fleet Avg Health"),
        el(
          "div",
          { className: "kpi-val", style: `color:${healthColor(s.avg_health_score)}` },
          `${s.avg_health_score}/100`
        ),
        el("div", { className: "kpi-sub" }, "Computed from cutover, IAM & jobs")
      ),
      el(
        "div",
        { className: "kpi-card" },
        el("div", { className: "kpi-label" }, "Tool Executions"),
        el("div", { className: "kpi-val" }, String(jobTotal)),
        el(
          "div",
          { className: "kpi-sub" },
          `${s.job_counts.succeeded} succeeded \u2022 ${s.job_counts.failed} failed`
        )
      ),
      el(
        "div",
        { className: "kpi-card" },
        el("div", { className: "kpi-label" }, "Cutover Checks"),
        el("div", { className: "kpi-val" }, `${s.cutover_counts.pass}/${cutTotal}`),
        el(
          "div",
          { className: "kpi-sub" },
          `${s.cutover_counts.warn} warn \u2022 ${s.cutover_counts.fail} fail`
        )
      )
    );

    const q = state.search.toLowerCase();
    const filteredClients = state.clients.filter(
      (c) =>
        !q ||
        c.name.toLowerCase().includes(q) ||
        c.domain.toLowerCase().includes(q) ||
        (c.tags || []).some((t) => t.toLowerCase().includes(q))
    );

    $("#client-grid").replaceChildren(
      ...filteredClients.map((c) =>
        el(
          "div",
          {
            className: "client-card",
            dataset: { client: c.id },
            onClick: async () => {
              await loadClientDetail(c.id);
              setView("client", c.id);
            },
          },
          el(
            "div",
            { className: "client-card-top" },
            el(
              "div",
              {},
              el("div", { className: "client-name" }, c.name),
              el("div", { className: "client-domain" }, c.domain)
            ),
            el("span", { className: `badge badge-${c.status}` }, `${c.health_score}/100`)
          ),
          el(
            "div",
            { className: "health-bar-bg" },
            el("div", {
              className: "health-bar-fill",
              style: `width:${c.health_score}%;background:${healthColor(c.health_score)}`,
            })
          ),
          el(
            "div",
            { className: "muted", style: "font-size:12px;" },
            "Tier: ",
            el("strong", {}, c.tier),
            ` \u2022 Jobs: ${c.job_count || 0} \u2022 Failed Checks: ${c.failed_cutover_checks || 0}`
          ),
          el(
            "div",
            { className: "tag-row" },
            ...(c.tags || []).map((t) => el("span", { className: "tag" }, t))
          )
        )
      )
    );

    const recent = (s.recent_jobs || []).slice(0, 8);
    $("#overview-jobs").replaceChildren(
      buildJobsTable(recent, (jobId) => {
        state.selectedJobId = jobId;
        setView("jobs");
      })
    );
  }

  function buildJobsTable(jobs, onSelectJob) {
    if (!jobs.length) {
      return el("div", { className: "muted" }, "No jobs match the current filter.");
    }
    return el(
      "table",
      {},
      el(
        "thead",
        {},
        el(
          "tr",
          {},
          el("th", {}, "Client"),
          el("th", {}, "Tool"),
          el("th", {}, "Mode"),
          el("th", {}, "Status"),
          el("th", {}, "Summary"),
          el("th", {}, "Timestamp")
        )
      ),
      el(
        "tbody",
        {},
        ...jobs.map((j) =>
          el(
            "tr",
            {
              className: "clickable",
              dataset: { jobId: j.id },
              onClick: () => onSelectJob(j.id),
            },
            el("td", {}, el("code", {}, j.client_id)),
            el("td", {}, el("strong", {}, j.tool)),
            el("td", {}, j.mode),
            el("td", {}, el("span", { className: `badge badge-${j.status}` }, j.status)),
            el("td", {}, j.summary || j.command),
            el("td", { className: "muted" }, j.created_at)
          )
        )
      )
    );
  }

  function renderClientDetail() {
    const detail = state.clientDetail;
    if (!detail) return;
    const c = detail.client;

    $("#page-title").textContent = c.name;
    $("#page-subtitle").textContent = `${c.domain} • ${c.tier} • ${c.primary_contact || "No primary contact"}`;

    const toolSelect = el(
      "select",
      { id: "quick-tool-select" },
      ...state.tools.map((t) => el("option", { value: t.id }, t.id))
    );

    $("#client-header").replaceChildren(
      el(
        "div",
        {},
        el(
          "div",
          { style: "display:flex;align-items:center;gap:10px;flex-wrap:wrap;" },
          el("h2", { style: "margin:0;" }, c.name),
          el("span", { className: `badge badge-${c.status}` }, `${c.health_score}/100 (${c.status})`),
          el("span", { className: "tag" }, c.tier)
        ),
        el("div", { className: "muted", style: "margin-top:6px;" }, c.notes || "No operational notes.")
      ),
      el(
        "div",
        { style: "display:flex;gap:8px;flex-wrap:wrap;align-items:center;" },
        toolSelect,
        el(
          "button",
          {
            id: "btn-quick-run",
            className: "btn btn-primary",
            onClick: async () => {
              await triggerToolRun(c.id, toolSelect.value, "");
            },
          },
          "Run Tool"
        ),
        el(
          "a",
          {
            className: "btn btn-secondary",
            href: `/api/clients/${encodeURIComponent(c.id)}/report?format=html`,
            target: "_blank",
          },
          "HTML Report"
        ),
        el(
          "a",
          {
            className: "btn btn-secondary",
            href: `/api/clients/${encodeURIComponent(c.id)}/report?format=md`,
            target: "_blank",
          },
          "MD Report"
        )
      )
    );

    $$(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === state.activeTab);
    });
    $$(".tab-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `tab-${state.activeTab}`);
    });

    renderIamTab(detail.iam_graph || { nodes: [], edges: [], blast_paths: [] });
    renderCutoverTab(c.id, detail.cutover_checks || []);
    $("#tab-client-jobs").replaceChildren(
      el(
        "div",
        { className: "panel" },
        buildJobsTable(detail.jobs || [], (jobId) => {
          state.selectedJobId = jobId;
          setView("jobs");
        })
      )
    );
  }

  function renderIamTab(graph) {
    const nodes = graph.nodes || [];
    const edges = graph.edges || [];
    const blastPaths = graph.blast_paths || [];

    if (!nodes.length) {
      $("#tab-iam").replaceChildren(
        el(
          "div",
          { className: "panel muted" },
          "No IAM graph recorded yet. Run ",
          el("code", {}, "iam-blast"),
          " to generate one."
        )
      );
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

    const edgeEls = edges
      .map((e) => {
        const s = pos[e.source];
        const d = pos[e.target];
        if (!s || !d) return null;
        const x1 = s.x + nodeW;
        const y1 = s.y + nodeH / 2;
        const x2 = d.x;
        const y2 = d.y + nodeH / 2;
        const mx = (x1 + x2) / 2;
        const stroke = e.critical ? "#ef4444" : "#475569";
        const sw = e.critical ? 2.5 : 1.5;
        const attrs = {
          d: `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`,
          fill: "none",
          stroke,
          "stroke-width": String(sw),
          opacity: "0.9",
        };
        if (!e.critical) {
          attrs["stroke-dasharray"] = "4 3";
        }
        return svgEl("path", attrs);
      })
      .filter(Boolean);

    const nodeEls = Object.values(pos).map(({ x, y, node }) => {
      const selected = node.id === state.selectedIamNodeId;
      const rc = riskColor(node.risk);
      return svgEl(
        "g",
        {
          class: "iam-node",
          "data-node-id": node.id,
          onClick: () => {
            state.selectedIamNodeId = node.id;
            renderIamTab(graph);
          },
        },
        svgEl("rect", {
          x: String(x),
          y: String(y),
          width: String(nodeW),
          height: String(nodeH),
          rx: "8",
          fill: "#161f33",
          stroke: selected ? "#ffffff" : rc,
          "stroke-width": selected ? "2.5" : "1.6",
        }),
        svgEl("circle", {
          cx: String(x + 12),
          cy: String(y + 16),
          r: "4.5",
          fill: rc,
        }),
        svgEl(
          "text",
          {
            x: String(x + 22),
            y: String(y + 19),
            fill: "#f1f5f9",
            "font-size": "11.5",
            "font-weight": "700",
          },
          node.label.slice(0, 18)
        ),
        svgEl(
          "text",
          {
            x: String(x + 12),
            y: String(y + 37),
            fill: "#94a3b8",
            "font-size": "10",
          },
          `${node.type.toUpperCase()} \u2022 ${node.risk.toUpperCase()}`
        )
      );
    });

    const selectedNode = nodes.find((n) => n.id === state.selectedIamNodeId) || nodes[0];
    const outgoing = edges.filter((e) => e.source === selectedNode.id);
    const incoming = edges.filter((e) => e.target === selectedNode.id);

    const svgNode = svgEl(
      "svg",
      { class: "iam-svg", viewBox: `0 0 ${width} ${height}` },
      ...edgeEls,
      ...nodeEls
    );

    $("#tab-iam").replaceChildren(
      el(
        "div",
        { className: "iam-layout" },
        el(
          "div",
          { className: "iam-canvas-wrap" },
          el(
            "div",
            { style: "display:flex;justify-content:space-between;margin-bottom:8px;font-size:12px;" },
            el(
              "span",
              { className: "muted" },
              "Tier 0: Principals \u2192 Tier 1: Groups \u2192 Tier 2: Roles \u2192 Tier 3: Apps/Resources"
            ),
            el("span", { style: "color:#f87171;" }, "\u2501 Critical Blast Path")
          ),
          svgNode
        ),
        el(
          "div",
          { className: "panel" },
          el("h3", { style: "margin-top:0;" }, "Node Inspector"),
          el(
            "div",
            { style: "margin-bottom:8px;" },
            el("strong", {}, selectedNode.label),
            el(
              "span",
              { className: `badge badge-${selectedNode.risk}`, style: "margin-left:6px;" },
              selectedNode.risk
            )
          ),
          el(
            "div",
            { className: "muted", style: "font-size:12px;margin-bottom:12px;" },
            selectedNode.detail || "No details"
          ),
          el(
            "div",
            { style: "font-size:12px;margin-bottom:10px;" },
            el("strong", {}, `Inbound (${incoming.length}): `),
            incoming.map((e) => e.source).join(", ") || "None",
            el("br"),
            el("strong", {}, `Outbound (${outgoing.length}): `),
            outgoing.map((e) => e.target).join(", ") || "None"
          ),
          el("hr", { style: "border:none;border-top:1px solid var(--border);margin:12px 0;" }),
          el("h4", { style: "margin:0 0 8px 0;" }, "Blast-Radius Paths"),
          ...blastPaths.map((bp) =>
            el(
              "div",
              { style: "margin-bottom:10px;font-size:12px;" },
              el("span", { className: `badge badge-${bp.severity}` }, bp.severity),
              el("div", { style: "margin-top:4px;font-weight:600;" }, bp.title),
              el("div", { className: "muted", style: "margin-top:2px;" }, bp.remediation)
            )
          )
        )
      )
    );
  }

  function renderCutoverTab(clientId, checks) {
    const phases = ["pre-flight", "dns-mx", "firewall-nat", "validation"];
    const byPhase = Object.fromEntries(phases.map((p) => [p, []]));
    checks.forEach((c) => {
      if (!byPhase[c.phase]) byPhase[c.phase] = [];
      byPhase[c.phase].push(c);
    });

    const updateCheckStatus = async (checkId, status) => {
      try {
        await api(
          `/api/clients/${encodeURIComponent(clientId)}/cutover/${encodeURIComponent(checkId)}`,
          {
            method: "PATCH",
            body: JSON.stringify({ status }),
          }
        );
        toast(`Updated check to ${status.toUpperCase()}`);
        await loadAll();
      } catch (err) {
        toast(`Error: ${err.message}`);
      }
    };

    $("#tab-cutover").replaceChildren(
      el(
        "div",
        { className: "cutover-phases" },
        ...Object.entries(byPhase).map(([phase, items]) =>
          el(
            "div",
            { className: "phase-col" },
            el("div", { className: "phase-title" }, `${phase} (${items.length})`),
            ...(items.length
              ? items.map((chk) =>
                  el(
                    "div",
                    { className: "check-card" },
                    el(
                      "div",
                      { style: "display:flex;justify-content:space-between;align-items:center;gap:6px;" },
                      el("strong", {}, chk.name),
                      el("span", { className: `badge badge-${chk.status}` }, chk.status)
                    ),
                    el(
                      "div",
                      { className: "muted", style: "font-size:12px;margin-top:4px;" },
                      el("code", {}, chk.target),
                      ` \u2022 ${chk.latency_ms} ms`
                    ),
                    el("div", { style: "font-size:12px;margin-top:4px;" }, chk.detail),
                    el(
                      "div",
                      { className: "check-actions" },
                      el(
                        "button",
                        {
                          className: "btn btn-sm",
                          onClick: () => updateCheckStatus(chk.id, "pass"),
                        },
                        "Pass"
                      ),
                      el(
                        "button",
                        {
                          className: "btn btn-sm",
                          onClick: () => updateCheckStatus(chk.id, "warn"),
                        },
                        "Warn"
                      ),
                      el(
                        "button",
                        {
                          className: "btn btn-sm",
                          onClick: () => updateCheckStatus(chk.id, "fail"),
                        },
                        "Fail"
                      )
                    )
                  )
                )
              : [el("div", { className: "muted", style: "font-size:12px;" }, "No checks in this phase.")])
          )
        )
      )
    );
  }

  function renderToolRunner() {
    const select = $("#runner-client-select");
    const prev = select.value || state.activeClientId || state.clients[0]?.id || "";
    select.replaceChildren(
      ...state.clients.map((c) => el("option", { value: c.id }, `${c.name} (${c.domain})`))
    );
    if (prev) select.value = prev;

    $("#tool-grid").replaceChildren(
      ...state.tools.map((t) => {
        const argsInput = el("input", {
          className: "tool-args-input",
          dataset: { tool: t.id },
          value: t.default_args,
          style: "width:100%;",
        });
        const runBtn = el(
          "button",
          {
            className: "btn btn-primary btn-run-tool",
            dataset: { tool: t.id },
            onClick: async () => {
              const cid = $("#runner-client-select").value;
              if (!cid) return toast("Create or select a client first.");
              await triggerToolRun(cid, t.id, argsInput.value || "");
            },
          },
          `Execute ${t.id}`
        );
        return el(
          "div",
          { className: "tool-card" },
          el(
            "div",
            {},
            el(
              "div",
              { className: "tool-head" },
              el("strong", {}, t.name),
              el("span", { className: "tag" }, t.cli_available ? "CLI on PATH" : "Built-in Adapter")
            ),
            el("div", { className: "muted", style: "font-size:12px;margin:6px 0;" }, t.description),
            argsInput
          ),
          runBtn
        );
      })
    );
  }

  function renderJobsView() {
    const statusFilter = $("#jobs-status-filter").value;
    const q = state.search.toLowerCase();
    const filtered = state.jobs.filter((j) => {
      if (statusFilter && j.status !== statusFilter) return false;
      if (q && !`${j.client_id} ${j.tool} ${j.summary}`.toLowerCase().includes(q)) return false;
      return true;
    });

    $("#jobs-table-wrap").replaceChildren(
      buildJobsTable(filtered, (jobId) => {
        state.selectedJobId = jobId;
        renderJobInspector();
      })
    );

    if (!state.selectedJobId && filtered.length) {
      state.selectedJobId = filtered[0].id;
    }
    renderJobInspector();
  }

  function renderJobInspector() {
    const job = state.jobs.find((j) => j.id === state.selectedJobId);
    if (!job) {
      $("#job-inspector").replaceChildren(
        el("div", { className: "muted" }, "Select a job to inspect output.")
      );
      return;
    }
    $("#job-inspector").replaceChildren(
      el(
        "div",
        { style: "display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;" },
        el("strong", {}, `${job.tool} (${job.client_id})`),
        el("span", { className: `badge badge-${job.status}` }, job.status)
      ),
      el(
        "div",
        { className: "muted", style: "font-size:12px;margin-bottom:10px;" },
        el("code", {}, job.command)
      ),
      el("div", { style: "font-size:12px;font-weight:600;margin-bottom:4px;" }, "STDOUT"),
      el("pre", {}, job.stdout || "(empty)"),
      job.stderr
        ? el(
            "div",
            { style: "font-size:12px;font-weight:600;margin:10px 0 4px;color:#f87171;" },
            "STDERR"
          )
        : null,
      job.stderr ? el("pre", {}, job.stderr) : null,
      el(
        "div",
        { style: "font-size:12px;font-weight:600;margin:10px 0 4px;" },
        "Structured Result JSON"
      ),
      el("pre", {}, JSON.stringify(job.result || {}, null, 2))
    );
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
