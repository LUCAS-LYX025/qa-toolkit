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

## 大列表与离线回灌

用例超过 50 条时，默认只铺前 50 条，工具栏出现「展开全部」按钮；状态筛选和文本搜索仍作用于全部用例，不会被上限截掉。这是从 coverity_metrics 的 `--table-row-cap` 借来的思路——大报告里一次性铺上千行 DOM，离线 HTML 也会卡。

拿到别人归档的 zip、但没当初的结果目录时，可以直接从 zip 反向渲染：

```bash
python -m qa_toolkit.cli report-from-zip report.zip --output restored_viewer.html
```

只在内存里读 zip 里的 `results.json` 与 trace，带体积/数量护栏；zip 损坏或没有 `results.json` 时以退出码 2 报错。

## 匿名化交付

报告要给第三方、又不想暴露用例名/人员名时：

```bash
python -m qa_toolkit.cli bundle-report results.json --anonymize --mapping-file archive/mapping.json
```

用例名与 ID 被换成稳定别名 `case_NNN`；同一 `--mapping-file` 跨多次导出复用同一别名，便于对方做趋势对比。mapping 写在 zip 外、权限仅属主可读，不进包；匿名包也不打包原始 trace 附件（附件 JSON 里仍含真实用例名）。匿名化默认关闭，开启后报告可读性下降，只在对外交付时开启。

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
