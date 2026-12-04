// qa-toolkit 交互式报告查看器
// 纯 TypeScript + 浏览器原生 API，无任何 npm 依赖。
// 构建：node web/report-viewer/build.mjs（用 node:module.stripTypeScriptTypes 剥离类型）
// 产物是单个自包含 HTML，数据由 Python 侧内联注入，离线双击即开。

type Status = "passed" | "failed" | "error" | "skipped" | string;

interface Assertion {
  description?: string;
  passed?: boolean;
  message?: string;
}

interface TracePhase {
  phase?: string;
  duration_ms?: number;
  summary?: string;
  assertions?: Assertion[];
  failures?: string[];
  variables?: Record<string, unknown>;
  request?: unknown;
  request_log?: unknown[];
  poll_attempts?: number;
  retry_attempts?: number;
  auth_checks?: number;
}

interface Detail {
  case_id?: string;
  test_name?: string;
  name?: string;
  method?: string;
  path?: string;
  status?: Status;
  status_code?: number | string;
  response_time?: number;
  error?: string;
  assertions?: Assertion[];
  url?: string;
  environment?: string;
  issue?: string;
  tms?: string;
  tags?: string[];
  category?: string;
  help_hint?: string;
  help_url?: string;
  xfail?: boolean;
  flaky?: boolean;
  is_flaky?: boolean;
  poll_attempts?: number;
  retry_attempts?: number;
  trace_phases?: TracePhase[];
  trace_path?: string;
  response_body?: unknown;
  headers?: unknown;
  parameters?: unknown;
}

interface Results {
  total?: number;
  passed?: number;
  failed?: number;
  errors?: number;
  skipped?: number;
  success?: boolean;
  test_details?: Detail[];
  start_time?: number;
  end_time?: number;
  duration?: number;
  environment?: string;
  requested_mode?: string;
  executed_mode?: string;
}

interface TraceFile {
  case_id?: string;
  test_name?: string;
  status?: string;
  phases?: TracePhase[];
}

interface ViewerData {
  results: Results;
  traces: Record<string, TracePhase[]>;
}

const PHASE_LABELS: Record<string, string> = {
  setup: "setup · 前置",
  request: "request · 请求",
  assertion: "assertion · 断言",
  teardown: "teardown · 收尾",
};

// 对标 coverity_metrics 的 --table-row-cap：大报告默认只铺前 50 条，
// 其余按需展开，避免上千行 DOM 把离线 HTML 拖卡。筛选仍作用于全部用例。
const TABLE_ROW_CAP = 50;

function escapeHtml(value: unknown): string {
  const text = value === null || value === undefined ? "" : String(value);
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeUrl(value: unknown): string {
  const text = String(value || "").trim();
  return /^https?:\/\//i.test(text) ? escapeHtml(text) : "";
}

function num(value: unknown, fallback = 0): number {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

function readJson<T>(id: string, fallback: T): T {
  const node = document.getElementById(id);
  if (!node || !node.textContent) return fallback;
  const raw = node.textContent.trim();
  if (!raw || raw.startsWith("__QA_")) return fallback;
  try {
    return JSON.parse(raw) as T;
  } catch (_err) {
    return fallback;
  }
}

function loadData(): ViewerData {
  const results = readJson<Results>("qa-results", {} as Results);
  const traceList = readJson<TraceFile[]>("qa-traces", []);
  const traces: Record<string, TracePhase[]> = {};
  for (const item of traceList) {
    const key = String(item.case_id || item.test_name || "");
    if (key && Array.isArray(item.phases)) traces[key] = item.phases;
  }
  return { results, traces };
}

function statusClass(status: Status): string {
  const s = String(status || "").toLowerCase();
  if (s === "passed") return "ok";
  if (s === "failed" || s === "error") return "bad";
  return "muted";
}

function statusLabel(status: Status): string {
  const s = String(status || "unknown").toLowerCase();
  const map: Record<string, string> = {
    passed: "通过",
    failed: "失败",
    error: "错误",
    skipped: "跳过",
  };
  return map[s] || s;
}

function fmtDuration(value: unknown): string {
  const n = num(value, 0);
  if (n <= 0) return "—";
  return n < 1000 ? `${Math.round(n)} ms` : `${(n / 1000).toFixed(2)} s`;
}

function renderStats(results: Results, totalDetails: number): string {
  const total = num(results.total, totalDetails);
  const passed = num(results.passed, 0);
  const failed = num(results.failed, 0);
  const errors = num(results.errors, 0);
  const skipped = num(results.skipped, 0);
  const rate = total > 0 ? ((passed / total) * 100).toFixed(1) : "0.0";
  const cells: Array<[string, string, string]> = [
    ["用例总数", String(total), ""],
    ["通过", String(passed), "ok"],
    ["失败", String(failed), "bad"],
    ["错误", String(errors), "bad"],
    ["跳过", String(skipped), "muted"],
    ["成功率", `${rate}%`, rate === "100.0" ? "ok" : ""],
  ];
  return cells
    .map(
      ([label, value, tone]) =>
        `<div class="stat ${tone}"><span class="stat-value">${escapeHtml(value)}</span><span class="stat-label">${escapeHtml(label)}</span></div>`
    )
    .join("");
}

function renderMeta(results: Results): string {
  const parts: string[] = [];
  if (results.environment) parts.push(`环境 <b>${escapeHtml(results.environment)}</b>`);
  if (results.executed_mode) parts.push(`模式 <b>${escapeHtml(results.executed_mode)}</b>`);
  if (results.duration) parts.push(`耗时 <b>${fmtDuration(results.duration * 1000)}</b>`);
  const start = num(results.start_time, 0);
  if (start > 0) {
    const d = new Date(start * 1000);
    parts.push(`开始 <b>${escapeHtml(d.toLocaleString())}</b>`);
  }
  return parts.length ? `<div class="meta">${parts.join("　·　")}</div>` : "";
}

function renderAssertions(items: Assertion[] | undefined): string {
  if (!Array.isArray(items) || items.length === 0) return "";
  const rows = items
    .map((a) => {
      const ok = a.passed === true;
      const icon = ok ? "✓" : "✕";
      const label = a.description || a.message || "(未命名断言)";
      return `<li class="${ok ? "ok" : "bad"}"><span class="mark">${icon}</span>${escapeHtml(label)}${
        a.message && a.description ? `<span class="dim"> — ${escapeHtml(a.message)}</span>` : ""
      }</li>`;
    })
    .join("");
  return `<div class="block"><h4>断言</h4><ul class="assertions">${rows}</ul></div>`;
}

function renderPhases(phases: TracePhase[]): string {
  if (!Array.isArray(phases) || phases.length === 0) return "";
  const rows = phases
    .map((p, index) => {
      const key = String(p.phase || "").toLowerCase();
      const label = PHASE_LABELS[key] || escapeHtml(p.phase || `阶段 ${index + 1}`);
      const bits: string[] = [];
      if (p.duration_ms !== undefined) bits.push(`${fmtDuration(p.duration_ms)}`);
      if (num(p.poll_attempts, 0) > 0) bits.push(`poll ×${num(p.poll_attempts, 0)}`);
      if (num(p.retry_attempts, 0) > 0) bits.push(`retry ×${num(p.retry_attempts, 0)}`);
      if (num(p.auth_checks, 0) > 0) bits.push(`auth ×${num(p.auth_checks, 0)}`);
      const failures = Array.isArray(p.failures) ? p.failures : [];
      const failureHtml = failures.length
        ? `<div class="phase-failures">${failures
            .map((f) => `<div>${escapeHtml(f)}</div>`)
            .join("")}</div>`
        : "";
      const summary = p.summary ? `<div class="dim">${escapeHtml(p.summary)}</div>` : "";
      return `<li><div class="phase-head"><span class="phase-name">${escapeHtml(label)}</span><span class="dim">${bits
        .map(escapeHtml)
        .join("　·　")}</span></div>${summary}${failureHtml}</li>`;
    })
    .join("");
  return `<div class="block"><h4>执行轨迹（四阶段）</h4><ol class="timeline">${rows}</ol></div>`;
}

function renderHelp(detail: Detail): string {
  const url = safeUrl(detail.help_url);
  const hint = escapeHtml(detail.help_hint || "");
  if (!url && !hint) return "";
  const body = url
    ? `<a href="${url}" target="_blank" rel="noopener noreferrer">${hint || "查看修复建议"} ↗</a>`
    : `<span>${hint}</span>`;
  const category = detail.category ? `<span class="tag">${escapeHtml(detail.category)}</span>` : "";
  return `<div class="help"><strong>修复建议</strong> ${category}${body}</div>`;
}

function renderMarks(detail: Detail): string {
  const marks: string[] = [];
  if (detail.xfail) marks.push("xfail 预期失败");
  if (detail.flaky || detail.is_flaky) marks.push("Flaky");
  if (num(detail.poll_attempts, 0) > 0) marks.push(`poll ×${num(detail.poll_attempts, 0)}`);
  if (num(detail.retry_attempts, 0) > 0) marks.push(`retry ×${num(detail.retry_attempts, 0)}`);
  if (Array.isArray(detail.tags)) {
    for (const t of detail.tags) marks.push(`#${String(t)}`);
  }
  if (marks.length === 0) return "";
  return `<div class="marks">${marks.map((m) => `<span class="tag">${escapeHtml(m)}</span>`).join("")}</div>`;
}

function renderRaw(label: string, value: unknown): string {
  if (value === undefined || value === null || value === "") return "";
  let text: string;
  try {
    text = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  } catch (_err) {
    text = String(value);
  }
  return `<div class="block"><h4>${escapeHtml(label)}</h4><pre>${escapeHtml(text.slice(0, 4000))}</pre></div>`;
}

function renderDetail(detail: Detail, traces: Record<string, TracePhase[]>, index = 0): string {
  const key = String(detail.case_id || detail.test_name || "");
  const phases =
    (Array.isArray(detail.trace_phases) && detail.trace_phases.length > 0
      ? detail.trace_phases
      : traces[key]) || [];
  const title = detail.test_name || detail.name || detail.case_id || "(未命名用例)";
  const method = detail.method ? `<span class="method">${escapeHtml(detail.method)}</span>` : "";
  const path = detail.path || detail.url || "";
  const bits: string[] = [];
  if (detail.status_code !== undefined && detail.status_code !== null && detail.status_code !== "") {
    bits.push(`HTTP ${escapeHtml(detail.status_code)}`);
  }
  if (num(detail.response_time, 0) > 0) bits.push(fmtDuration(num(detail.response_time, 0) * 1000));
  if (detail.environment) bits.push(escapeHtml(detail.environment));
  const links: string[] = [];
  if (safeUrl(detail.issue)) links.push(`<a href="${safeUrl(detail.issue)}" target="_blank" rel="noopener noreferrer">issue ↗</a>`);
  if (safeUrl(detail.tms)) links.push(`<a href="${safeUrl(detail.tms)}" target="_blank" rel="noopener noreferrer">TMS ↗</a>`);

  return `<details class="case ${statusClass(detail.status || "")}" data-index="${index}" data-status="${escapeHtml(
    String(detail.status || "").toLowerCase()
  )}" data-search="${escapeHtml(
    `${title} ${path} ${detail.method || ""} ${(detail.tags || []).join(" ")}`.toLowerCase()
  )}">
  <summary>
    <span class="badge ${statusClass(detail.status || "")}">${escapeHtml(statusLabel(detail.status || ""))}</span>
    ${method}<span class="case-title">${escapeHtml(title)}</span>
    <span class="dim case-path">${escapeHtml(path)}</span>
    <span class="dim case-meta">${bits.join("　·　")}${links.length ? "　·　" + links.join(" ") : ""}</span>
  </summary>
  <div class="case-body">
    ${renderMarks(detail)}
    ${renderHelp(detail)}
    ${detail.error ? `<div class="block"><h4>错误</h4><pre class="err">${escapeHtml(detail.error)}</pre></div>` : ""}
    ${renderAssertions(detail.assertions)}
    ${renderPhases(phases)}
    ${renderRaw("响应体", detail.response_body)}
    ${renderRaw("请求头", detail.headers)}
    ${renderRaw("请求参数", detail.parameters)}
  </div>
</details>`;
}

function applyFilter(status: string, query: string, showAll: boolean): void {
  const q = query.trim().toLowerCase();
  const nodes = document.querySelectorAll<HTMLElement>(".case");
  let shown = 0;
  for (const node of Array.from(nodes)) {
    const statusOk = status === "all" || node.dataset.status === status;
    const queryOk = !q || (node.dataset.search || "").indexOf(q) !== -1;
    const index = Number(node.dataset.index || 0);
    const capOk = showAll || q !== "" || status !== "all" || index < TABLE_ROW_CAP;
    const visible = statusOk && queryOk && capOk;
    node.style.display = visible ? "" : "none";
    if (visible) shown += 1;
  }
  const counter = document.getElementById("qa-count");
  if (counter) counter.textContent = `显示 ${shown} / ${nodes.length} 条`;
  const toggle = document.getElementById("qa-cap-toggle") as HTMLButtonElement | null;
  if (toggle) {
    toggle.style.display = nodes.length > TABLE_ROW_CAP ? "" : "none";
    toggle.textContent = showAll ? `收起至 ${TABLE_ROW_CAP} 条` : `展开全部 ${nodes.length} 条`;
  }
}

function mount(): void {
  const data = loadData();
  const details = Array.isArray(data.results.test_details) ? data.results.test_details : [];
  const root = document.getElementById("qa-app");
  if (!root) return;

  if (details.length === 0 && !num(data.results.total, 0)) {
    root.innerHTML =
      '<div class="empty">这份查看器还没有内联数据。<br>用 <code>python -m qa_toolkit.cli report-viewer results.json</code> 生成，或直接打开 <code>bundle-report</code> 打出的 zip 里的 <code>report_viewer.html</code>。</div>';
    return;
  }

  root.innerHTML = `
    <header>
      <h1>接口测试报告</h1>
      ${renderMeta(data.results)}
    </header>
    <section class="stats">${renderStats(data.results, details.length)}</section>
    <section class="toolbar">
      <label>状态
        <select id="qa-status">
          <option value="all">全部</option>
          <option value="failed">失败</option>
          <option value="error">错误</option>
          <option value="passed">通过</option>
          <option value="skipped">跳过</option>
        </select>
      </label>
      <label>搜索 <input id="qa-query" type="search" placeholder="用例名 / 路径 / 标签" autocomplete="off"></label>
      <button id="qa-cap-toggle" type="button" class="cap-toggle" style="display:none"></button>
      <span id="qa-count" class="dim"></span>
    </section>
    <section class="cases">${details.map((d, i) => renderDetail(d, data.traces, i)).join("")}</section>
    <footer>qa-toolkit · 单文件离线报告 · 数据已内联，无外部请求</footer>
  `;

  const statusEl = document.getElementById("qa-status") as HTMLSelectElement | null;
  const queryEl = document.getElementById("qa-query") as HTMLInputElement | null;
  const capEl = document.getElementById("qa-cap-toggle") as HTMLButtonElement | null;
  let showAll = false;
  const refresh = () => applyFilter(statusEl?.value || "all", queryEl?.value || "", showAll);
  statusEl?.addEventListener("change", refresh);
  queryEl?.addEventListener("input", refresh);
  capEl?.addEventListener("click", () => {
    showAll = !showAll;
    refresh();
  });
  refresh();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mount);
} else {
  mount();
}
