# core 层依赖纪律（简版 DEPS.list）

借鉴 Playwright 的 `DEPS.list`：把架构约束写进仓库，而不是口头约定。改动前先看这里，重构时照此校验。

## 分层与允许依赖

| 层 | 模块 | 允许依赖 | 禁止 |
| --- | --- | --- | --- |
| 入口 | `cli.py` | `core/*`、`reporting/*`、`paths` | UI 层（`ui/*`）、Streamlit |
| 执行 | `api_test_core.py`、`script_sandbox.py`、`assertion_rules.py` | 标准库、`requests`、同级 core 纯函数 | `ui/*`、`reporting/*`、其他工具页 |
| 横切 | `failure_categories.py`、`run_history.py`、`notification.py` | 标准库、`paths` | 执行层内部函数、报告层 |
| 报告 | `reporting/*`、`api_automation_registry.py` 的导出器 | `core/*` 的纯函数与数据结构 | 反向调用执行层 |
| 页面 | `ui/pages/*`、`ui/components/*` | `core/*`、`tools/*`、`config/*` | 直接发网络请求（走 core 护栏） |

## 硬约束

1. **执行层不认识报告长什么样**：执行只产出数据字典（`CASE_RESULT::`），报告层负责渲染；新增字段走 manifest + 报告双改，不在执行层拼 HTML。
2. **横切模块保持无状态副作用可控**：`notification.py` 只做单次出站 POST 且失败静默；`run_history.py` 只 append + trim，不解析业务断言。
3. **沙箱是唯一的用户表达式入口**：任何新白名单函数必须同时进 `script_sandbox.RUNTIME_SOURCE` 与其 Python 侧校验，不能在 DSL 外 open/eval/exec。
4. **安全护栏不可绕**：新增会发请求的工具必须复用 `validate_target_url`（SSRF/内网/元数据地址拦截），不得自行拼接请求。
5. **生成脚本模板内禁用三引号 docstring**：`api_test_core.py` 的 `template = """..."""` 内新增函数只能用 `#` 注释，否则截断外层字符串。

## 变更检查

新增 core 模块时，在本文件补一行；改依赖方向时先开 Issue 说明原因（参照 CONTRIBUTING.md 的「较大改动」约定）。
