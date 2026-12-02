// 零 npm 依赖的 TypeScript 构建：用 Node 22 内置的 stripTypeScriptTypes 剥离类型，
// 把结果内联进 shell.html，产出一个自包含 HTML。
// 用法：node web/report-viewer/build.mjs
// 需要 Node >= 22.6（type stripping）；产物已提交进仓库，使用者不需要 Node。

import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { stripTypeScriptTypes } from "node:module";
import { Script } from "node:vm";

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

mkdirSync(dirname(outputPath), { recursive: true });
writeFileSync(outputPath, html, "utf8");
console.log(`已生成 ${outputPath} (${Buffer.byteLength(html, "utf8")} bytes)`);
