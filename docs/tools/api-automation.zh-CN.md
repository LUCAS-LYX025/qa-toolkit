# 接口自动化测试：从文档到归档的完整链路

这是工具箱里链路最长的一个工具。本文只讲它一条线怎么走通；界面上每一步长什么样，见 [界面与功能演示](../SCREENSHOTS.zh-CN.md#31-接口自动化测试)。

## 整条链路

```
导入接口文档 → 预览接口清单 → 生成用例 → 执行 → 看报告 → 归档复用
```

六步里最容易出问题的是**第二步**——生成出来的用例对不对，全看你在这里核对得细不细。

## 1. 导入

支持拖拽上传，单文件 50 MB，格式：`XLSX / XLS / JSON / HAR / BRU / TXT / MD / YAML / YML`，也能直接粘贴 Curl。

手上没有文档想先跑通流程，点页面上的 **🧬 JSONPlaceholder** 或 **👥 ReqRes** 用内置示例。点完立刻能看到三个数字：**当前接口数 / 来源 / 执行模式**——先确认这三个数字对，再往下走。

## 2. 预览接口清单（关键）

在 **Step 2 预览接口清单** 里逐个展开接口，核对：

| 核对项 | 常见错误 |
| --- | --- |
| HTTP 方法 | GET/POST 搞反，导致参数进错位置 |
| 路径 | 漏了版本号前缀（`/v1/...`） |
| 请求体 | 嵌套结构被拍平，或数组只留了第一个元素 |
| 期望状态码 | 把业务错误码 `200` 当成功 |

这一步跳过，后面生成的用例再漂亮也是错的。

## 3. 生成与执行

清单确认无误后往下走生成和执行。执行时几个值得开的开关：

- **认证态自愈**：配置 `auth_validate`（受限 DSL 表达式，能读变量池）配 `auth_retry: 1`，前置脚本跑完校验登录态，失效自动重跑一次，避免 token 过期导致整批挂掉。
- **失败附件保留**：失败用例会把完整请求头、参数、响应头与响应体落盘到 `workspace/api_cases/attachments/<用例>_attachment.json`（报告里的响应体是截断版，附件是完整版）。
- **回放噪声字段**：HAR 回放里遇到时间戳、随机 ID 这类每次都变的字段，在 Step 3 的「回放噪声字段」里写点号路径（支持 `*`），生成时会把命中值替换成哨兵；比对只要求字段存在，不再比取值。CLI 用 `--noise-field data.createdAt`，可重复。别把业务关键字段放进去。

## 4. 看报告

报告关注四件事：状态码、响应时间、断言结果、失败归类。每条失败还带一条**修复建议**链接，指向超时 / 5xx / 断言失败对应的排障章节。

命令行跑法：

```bash
python -m qa_toolkit.cli run collection.yaml --json-out results.json --junit out.xml
python -m qa_toolkit.cli replay demo.har --base-url https://dev.example.com \
  --noise-field data.createdAt --junit replay.xml
```

`--junit out.xml` 直接给 CI 消费。

## 5. 归档复用

| 目的 | 操作 |
| --- | --- |
| 下次复用 | 点「💾 保存接口集合」 |
| 进 Git 做版本管理 | 点「📦 导出集合目录（YAML，Git 友好）」 |
| 打包全部产物 | `python -m qa_toolkit.cli bundle-report results.json --trace-policy failed` |

`--trace-policy` 三档：`all`（默认，全保留）、`failed`（只保留失败/错误/重试/Flaky 用例的 trace）、`none`（不打包附件）。HTML、JUnit 与结果 JSON 始终打包。

## 常见坑

- **导入后接口数为 0**：格式没识别出来。先确认文件不是带 BOM 的伪 JSON，HAR 文件要是标准导出的。
- **执行全 401**：先看认证态自愈有没有开；再看变量池里的 token 是不是过期了。
- **报告响应体被截断**：这是设计如此，完整版在附件里，见上面第 3 点。
- **噪声字段写了没生效**：路径要按期望响应里的实际嵌套写，例如 `data.items.*.id`；生成时没命中的路径会给告警。配置写进 `interface_manifest.json`，改完要重新生成用例。

## 相关文档

- [单文件离线报告查看器](report-viewer.zh-CN.md)
- [完整使用手册](../../MANUAL.md)
- [前后置脚本的安全沙箱说明](../../DESIGN.md)
