# 单文件离线报告查看器

报告查看器解决的不是"多一个页面"，而是**报告怎么交付**：一个 HTML 文件，数据全内联，断网双击就能看。渲染层用 TypeScript 写（`web/report-viewer/`），构建产物随包发布，用的人不需要装 Node。

## 什么时候用

| 场景 | 做法 |
| --- | --- |
| 报告发群里 / 拷 U 盘 / 当邮件附件 | 生成单文件 HTML，对方双击打开 |
| 失败用例要看执行过程 | `--attachments` 把 trace 目录也内联进去 |
| 接口测试想像 UI 测试那样回放 | 展开用例看四阶段轨迹 |

## 生成

先跑接口自动化并把结果存成 JSON：

```bash
python -m qa_toolkit.cli run collection.json --json-out results.json
```

再生成查看器：

```bash
python -m qa_toolkit.cli report-viewer results.json --output report.html --attachments traces/
```

`--attachments` 可选，指向 `*_trace.json` 所在目录；不传时只展示结果 JSON 里已有的 trace。`bundle-report` 打包时也会自动带上 `report_viewer.html`。

## 看什么

打开 `report.html` 后：

1. **按状态筛选**：先筛出失败用例，别在几百条通过用例里翻。
2. **按文本/标签搜索**：按用例名、路径或标签定位。
3. **展开一条用例**：能看到断言列表，以及 **setup / request / assertion / teardown** 四个阶段的耗时和摘要——错误原因、逐条断言都在这里。
4. **修复建议**：失败项带跳转链接，指向对应排障章节。

这就是接口测试"当时到底发生了什么"的回放能力。

## 为什么是单文件

| 传统报告 | 这里 |
| --- | --- |
| HTML + 一堆 JS/CSS 文件，漏发一个就样式全乱 | CSS、脚本、结果 JSON、trace 全部内联 |
| 要起服务或连后端 | 纯静态，双击即开，不连任何服务 |
| 用的人要装构建工具 | 构建产物已提交进仓库，日常使用零 Node |

## 构建（仅维护者需要）

```bash
node web/report-viewer/build.mjs
```

需要 Node ≥ 22.6，零 npm 依赖（用 Node 内置 `stripTypeScriptTypes` + `vm.Script` 校验）。CI 里有构建期 XSS 自检：喂恶意 payload 进去，转义被破坏就让构建失败。

## 相关文档

- [接口自动化测试](api-automation.zh-CN.md)
- [完整使用手册](../../MANUAL.md)
- [操作动图：筛出失败并展开四阶段轨迹](../SCREENSHOTS.zh-CN.md#81-单文件离线报告查看器)
