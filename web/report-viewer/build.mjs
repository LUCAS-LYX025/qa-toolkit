// 零 npm 依赖的 TypeScript 构建：用 Node 22 内置的 stripTypeScriptTypes 剥离类型，
// 把结果内联进 shell.html，产出一个自包含 HTML。
// 用法：node web/report-viewer/build.mjs
// 需要 Node >= 22.6（type stripping）；产物已提交进仓库，使用者不需要 Node。

import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { stripTypeScriptTypes } from "node:module";
import { createContext, Script } from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(here, "../..");
const sourcePath = join(here, "viewer.ts");
const shellPath = join(here, "shell.html");
const outputPath = join(repoRoot, "src/qa_toolkit/reporting/viewer/report_viewer.html");

if (typeof stripTypeScriptTypes !== "function") {
  console.error("需要 Node >= 22.6（node:module.stripTypeScriptTypes）");
  process.exit(1);
}

const ts = readFileSync(sourcePath, "utf8");
const js = stripTypeScriptTypes(ts, { mode: "strip" });
// 类型剥离后立刻做语法校验，避免把坏 JS 内联进产物（零 npm 依赖，无需 tsc）。
try {
  new Script(js);
} catch (err) {
  console.error(`剥离类型后的 JS 语法错误: ${err.message}`);
  process.exit(1);
}
// 构建期 XSS 自检：viewer.ts 把内联数据拼进 innerHTML，所有动态值必须经
// escapeHtml() 转义、URL 必须经 safeUrl() 白名单过滤。这里用最小 DOM stub
// 真实执行渲染函数，喂一组恶意 payload，确认产物里不会混入可执行标记。
// 比依赖 CodeQL 的 innerHTML 告警更可靠：谁改坏了转义，构建当场失败。
function assertNoUnsafeMarkup(strippedJs) {
  const sandbox = {
    console,
    document: {
      readyState: "loading",
      addEventListener() {},
      getElementById() { return null; },
      querySelectorAll() { return []; },
    },
  };
  createContext(sandbox);
  new Script(strippedJs).runInContext(sandbox);
  if (typeof sandbox.renderDetail !== "function" || typeof sandbox.safeUrl !== "function") {
    console.error("XSS 自检失败：渲染函数未导出，viewer.ts 结构可能被改坏");
    process.exit(1);
  }
  const evil = {
    case_id: "case_xss",
    test_name: '<img src=x onerror=alert(1)>',
    path: '</script><svg onload=alert(2)>',
    method: '"><script>alert(3)</script>',
    status: "failed",
    error: '<iframe src=javascript:alert(4)>',
    status_code: '<b>500</b>',
    environment: '<svg/onload=alert(5)>',
    category: '<img src=y onerror=alert(6)>',
    help_hint: '<script>alert(7)</script>',
    help_url: 'javascript:alert(8)',
    issue: 'data:text/html,<script>alert(9)</script>',
    tags: ['"><img src=z onerror=alert(10)>'],
    assertions: [{ description: '<svg onload=alert(11)>', passed: false, message: '"><b>x</b>' }],
  };
  const out = sandbox.renderDetail(evil, {});
  // 这些片段一旦原样出现，说明有动态值绕过了 escapeHtml 直接进了 HTML。
  const forbidden = [
    "<img src=x", "<svg onload", "<svg/onload", "<iframe", "<script",
    "</script", "javascript:alert(8)", 'href="javascript:', 'href="data:',
  ];
  const leaked = forbidden.filter((needle) => out.includes(needle));
  if (leaked.length) {
    console.error(`XSS 自检失败，未转义片段泄漏到 innerHTML: ${JSON.stringify(leaked)}`);
    process.exit(1);
  }
  // URL 白名单必须拒绝非 http(s) 协议。
  for (const bad of ["javascript:alert(1)", "data:text/html,x", "vbscript:msgbox", "//evil.example"]) {
    if (sandbox.safeUrl(bad) !== "") {
      console.error(`XSS 自检失败：safeUrl 放行了非 http(s) URL: ${bad}`);
      process.exit(1);
    }
  }
  console.log("XSS 自检通过：恶意 payload 全部被转义，URL 白名单生效");
}

assertNoUnsafeMarkup(js);

const shell = readFileSync(shellPath, "utf8");

if (!shell.includes("__QA_VIEWER_JS__")) {
  console.error("shell.html 缺少 __QA_VIEWER_JS__ 占位符");
  process.exit(1);
}

// 防止脚本内容里出现 </script> 提前闭合标签；JSON 里的 \/ 是合法转义。
const safeJs = js.replace(/<\/script/gi, "<\\/script");
const html = shell.replace("__QA_VIEWER_JS__", () => safeJs);

// 两个数据占位符必须保留，Python 侧运行时替换。
for (const marker of ["__QA_RESULTS_JSON__", "__QA_TRACES_JSON__"]) {
  if (!html.includes(marker)) {
    console.error(`产物丢失数据占位符: ${marker}`);
    process.exit(1);
  }
}
if (html.includes("__QA_VIEWER_JS__")) {
  console.error("脚本占位符未被替换");
  process.exit(1);
}

// --check：CI 里只校验「已提交的产物与当前源码一致」，不写文件。
// 这样 XSS 自检每次 PR 都跑，又不会因为构建脚本把产物改动带进工作区。
if (process.argv.includes("--check")) {
  let committed = "";
  try {
    committed = readFileSync(outputPath, "utf8");
  } catch {
    committed = "";
  }
  if (committed !== html) {
    console.error(
      "产物与 viewer.ts / shell.html 不一致，请运行 `node web/report-viewer/build.mjs` 重新构建并提交"
    );
    process.exit(1);
  }
  console.log("产物校验通过：与源码一致（XSS 自检已执行）");
} else {
  mkdirSync(dirname(outputPath), { recursive: true });
  writeFileSync(outputPath, html, "utf8");
  console.log(`已生成 ${outputPath} (${Buffer.byteLength(html, "utf8")} bytes)`);
}
