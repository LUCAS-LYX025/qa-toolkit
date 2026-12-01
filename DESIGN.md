# QA Toolkit 设计决策记录（Design Decisions）

这份文档记录**为什么这么设计**，而不是「怎么用」。用法见 [README.md](README.md) 和 [MANUAL.md](MANUAL.md)；缺陷修复与审计过程见 `QA_AUDIT_REPORT.md`、`docs/codeql-alerts-triage.md`。

把决策单独写下来，是为了让后来的人（包括未来的我）在改代码时知道哪些约束是有意为之、哪些边界不能随便拆。

---

## 1. 本地优先，不做账号体系

**决策**：工具默认在本机运行，`workspace/` 存上传文件、报告和任务记录；不登录、不联网也能用绝大多数工具。

**为什么**：目标用户是测试工程师，很多人处理的是公司内部数据。要求先注册账号、把需求文档传到别人的服务器，会直接劝退。本地运行意味着数据不出机，这是信任的起点。

**取舍**：没有账号就没有多用户隔离和团队协作。需要团队化时，通过 MCP 客户端接禅道 / JIRA / TAPD / 云效等外部系统（见 `tracking_registry.py`），而不是自己造一套用户中心。

## 2. 17 个工具装进一个 Streamlit 应用，而不是拆成多个服务

**决策**：所有工具是同一个应用里的不同页面，通过 `config/tool_routes.py` 路由，懒加载页面模块。

**为什么**：测试工程师的痛点往往跨工具——拿到需求先梳理、再生成用例、再测接口、最后看报告。拆成多个服务意味着多次登录、多次切换、数据无法串联。单应用 + 懒加载兼顾了「一个入口」和「不把启动变慢」。

**取舍**：单体应用的单个页面出错不能拖垮整站——`streamlit_app.py` 的 `_build_page_renderer` 对单页导入失败只跳过该页。

## 3. 注册中心模式：能力用 `register_*` 扩展，不写 if/elif

**决策**：每个工具域有一个 `*_registry.py`（`regex_registry`、`crypto_registry`、`api_performance_registry` 等 17 个）。下拉选项、规则、模板、导出格式都从注册表读取。

**为什么**：初期每个工具都是一堆 `if mode == "xxx"`。新增一种模式就要改页面、改 core、改测试，容易遗漏。注册中心把「有哪些能力」和「怎么渲染页面」解耦：业务方加一个 `register_*` 调用即可，页面零改动。

**约束**（这是有意的，不是多余的繁琐）：
- Spec 用 frozen dataclass——注册后不可变，避免全局状态被页面意外修改；
- getter 返回副本——调用方改了不会污染注册表；
- 重复注册需显式 `replace=True`——防止误覆盖内置能力；
- `reset_*_registry()` 供测试隔离——每个测试从干净状态开始。

## 4. 验收工作流：产物、验收、签字三分离

**决策**：借鉴 SoduWork 的三个对象分离——
- `WorkflowSpec`（`workflow_registry.py`）是不可变的方法定义：步骤 + 验收标准，**不写公司/模型/密钥**；
- 工具 + 用户输入是「绑定」，只存在于一次页面会话；
- 每次执行产生 `RunRecord`（`task_runner.py`），携带验收报告与人工签字，成为可追溯事实。

**为什么**：光「生成了一个东西」不算完成，测试工作必须有验收。但机器只能查客观标准（非空、无占位符、无密钥、JSON 可解析……），语义正确性必须人工签字。把两者分开，`CriterionSpec` 里 `check` 指向确定性检查器、`manual` 表示必须人确认，就不会出现「机器假装懂语义」的荒唐。

**取舍**：人工签字让流程多一步，但这正是「交付前把关」的价值——这是本工具区别于纯生成类工具的核心。

## 5. 安全护栏默认开启：SSRF / 内网 / 凭据脱敏

**决策**：所有会发网络请求的工具（`api_test_core`、`api_dev_registry`、`api_performance_tool` 等）默认拦截内网 / 回环 / 链路本地 / 云元数据地址，关闭自动重定向、逐跳复核；生成的脚本与报告统一走凭据脱敏。

**为什么**：测试工具天然会接触「用户粘贴的任意 URL」。如果没有护栏，一个恶意 URL 就能让本地工具去请求 `169.254.169.254`（云元数据）或 `127.0.0.1`（本地服务）。这不是理论风险。

**取舍**：本地联调时确实需要访问 `localhost`，所以保留 `allow_private_targets` 显式开关——默认安全，需要时用户自己承担。CodeQL 的 full-ssrf 告警不认自定义校验函数为净化器，甄别结论见 `docs/codeql-alerts-triage.md`；我们在 `_fetch_remote_content` 加了 DNS 重绑定校验作为纵深防御。

## 6. 提示词配置化：YAML + mtime 缓存

**决策**：提示词写在 `config/prompts/*.yaml`，`prompt_registry.py` 用「文件签名（mtime + size）作 LRU 缓存键」加载。

**为什么**：提示词需要频繁微调（措辞、覆盖维度、测试方法）。如果硬编码在 Python 里，改一句就要改代码、跑测试、走 PR、发新包。配置化后改 YAML 下次调用即生效，不发包不重启。对标 ai_test_agent 的 `skills/prompts/*.yaml` 机制。

**取舍**：配置化牺牲了「提示词随代码一起类型检查」的能力。用两点弥补：内置兜底（YAML 损坏时工具不崩）+ 回归测试校验关键片段存在。测试设计方法（等价类/边界值/判定表/场景法/错误推测/状态转换）也写进 YAML，默认全启用。

## 7. AI 只生成草案，确定性逻辑留在本地

**决策**：能被规则算出来的东西不交给 AI。需求条目提取、关键词映射、SequenceMatcher diff、百分位统计都是本地纯函数；AI 只做语义提取/映射的增强，且失败自动降级到本地结果。

**为什么**：AI 不稳定、要花钱、要联网。把「能确定的」留本地，既快又稳，还能离线用；AI 只在真正需要语义理解的地方补位。这也让核心逻辑可单测——不需要 mock 模型就能验证 90% 的行为。

## 8. 需求追踪与增量 Diff：本地打底，AI 增强

**决策**：`tools/requirement_traceability.py` 里，追踪矩阵和变更 Diff 都先跑本地算法（关键词映射 / `difflib.SequenceMatcher`），有 `api_config` 时才调 LLM 补充语义，失败即降级。

**为什么**：这是「需求 → 用例 → 验收」闭环里缺的一环——生成完用例后，要能回答「哪些需求漏测了」「需求改了哪些用例要重测」。本地算法保证离线可用、结果可复现；AI 增强提升语义准确率但不作为依赖。

**取舍**：本地关键词映射对同义表述不敏感（「登录」vs「登入」），置信度只是参考。所以界面上把它定位为「辅助发现缺口」，最终判断权在人。

## 9. 百分比与分位数口径统一走注册表

**决策**：压测的分位数（P50/P90/P95/P99）注册在 `api_performance_registry.py`，字段名 `p{N}_ms`，展示名 `{N}% Line`；计算口径 `nearest_rank`（JMeter 默认）或 `linear` 可切换，但**不自己写分位数函数**。

**为什么**：分位数算法有多种口径，混用会导致同一个数据报出不同结果。统一由 `_percentile` + 注册表驱动，新增分位只需注册一行，summary / per_sampler / 事务 / HTML / 页面表格自动同步。

## 10. 一键复制 curl：序列化用纯函数

**决策**：`curl_serializer.py` 把执行详情（`url/method/headers/parameters/body`）转成可复现的 curl；单引号做 shell 转义。报告失败详情直接 `st.code(..., language="bash")` 复用 Streamlit 自带复制；同时注册为导出格式（`.sh` 脚本）。

**为什么**：复现一个失败请求最快的方式就是拿到能直接跑的命令。放在 core 层做纯函数，既能单测，又能同时服务「界面复制」和「批量导出」两个入口。

## 11. 部署：Docker 与 Streamlit Cloud 双通道

**决策**：`Dockerfile` 用 `python:3.12-slim`，非 root 运行，暴露 8501 + healthcheck；GHCR 发布镜像；同时支持 Streamlit Cloud 直接从仓库部署。

**为什么**：本地开发者要一条命令跑起来，团队要一个链接分享。两条通道覆盖两种场景，且都从同一个仓库构建，不会出现「文档说一套、部署跑一套」。

**约束**：`COPY src/` 会把 `config/prompts/*.yaml` 一起打进镜像——新增配置目录时不要被 `.dockerignore` 误排除。

## 12. 开源治理作为产品的一部分

**决策**：MIT License、CODE_OF_CONDUCT（Contributor Covenant 2.1）、CONTRIBUTING、SECURITY.md、Private vulnerability reporting、Dependabot、CodeQL 全部就位；告警逐条甄别留档（`docs/codeql-alerts-triage.md`）。i18n 词库贡献流程写进 `CONTRIBUTING.md`，让四种语言能靠社区长期维护。

**为什么**：开源不是把代码推上去就完了。清晰的许可证、贡献规范和安全披露渠道，是别人敢用、敢贡献的前提。告警不盲目修、不盲目忽略，而是逐条判定真问题/误报并写清依据——这本身就是质量信号。

## 13. 四语言词库：中文原文作键，未覆盖自动回退

**决策**：`config/locales/{zh-CN,zh-TW,en-US,ko-KR}.json` 按「中文原文 → 译文」维护，界面文案统一经 `t()` 取词；缺词条时回退中文原文，而不是抛错或显示 key。

**为什么**：四种语言靠人工维护，译文一定滞后于代码。用中文原文当 key，新增文案时先能显示中文、不崩页面，翻译可以慢慢补——这比「漏一条就 KeyError」对贡献者友好得多。

**取舍**：首访定位做了三层降级——手动选择 > 浏览器记住的偏好 > `Accept-Language` 权重解析 > IP 国家码兜底（`core/locale_detector.py`）。IP 查询有 CORS 限制，所以浏览器语言先判、多数用户无需跨域请求；探测标记写 `sessionStorage` 去重，失败也不阻断渲染。服务端只保留纯函数，定位脚本由轻量组件注入。

## 14. 组件树桥接：单 iframe + 幂等标记放在 iframe realm

**决策**：首屏常驻的脚本（悬浮按钮、工具卡片点击桥接、工作区滚动）合并进**一个** `components.html` iframe；卡片点击的幂等标记挂在 iframe 自己的 `window` 上，而不是父 window。

**为什么**：`components.html` 的 iframe 在 Streamlit rerun 时会被重建。若把「已绑定监听」的标记放在父 window，rerun 后标记还在、新 iframe 里的监听却没绑上，就会出现「卡片第二次点击无反应」。把标记放回 iframe 自身的 realm，重建后自然重置，不会误判成已初始化。三个脚本原本各占一个 iframe，文档创建与 postMessage 桥接在 Streamlit Cloud 下是固定开销，合并后首页只用一个 iframe。

**取舍**：脚本间靠 IIFE 各自隔离，共用一个 iframe 不会互相污染；代价是要保证三段脚本的 DOM 选择器不冲突。这类「看似重复、实为防 rerun 竞态」的写法别顺手简化掉。

## 15. 注册中心就是我们的 kernel

**决策**：HTTP 方法、鉴权、断言策略、代码片段渲染、导出格式、分位数口径等可变能力，全部通过四张独立注册表（`api_automation_registry.py` / `api_performance_registry.py` / `api_security_registry.py` / `api_dev_registry.py`）的 `register_*` 暴露；核心只做确定性流程。

**为什么**：对标 Hoppscotch 的 `hoppscotch-kernel` —— 它把 IO / 网络 / 存储抽象成平台无关接口，让同一个应用跑在 Web、桌面、扩展上。我们要的不是多端，而是**让核心逻辑不随新增协议/鉴权/格式而改动**。新增一种鉴权方式、一种导出格式，只注册一个 spec，不改 core、不改页面、不改报告。

**取舍**：四张注册表刻意**不合并**成一张大全局配置——各模块的护栏语义不同（接口自动化有凭据脱敏、性能有分位数口径、安全有风险等级），合并后会互相污染。代价是同一个概念（比如协议白名单）要在四张表里各维护一次，这是可接受的重复。

## 16. 前后置脚本：受限 DSL + ast 白名单，不做完整 JS

**决策**：接口自动化支持变量池与前后置脚本，但用户写的是受限 DSL（每行一条 `set` / `expect`，表达式只能调用 `json_path`、`now`、`random_str` 等白名单函数），不是完整 JavaScript 或 Python。运行时走 `ast.parse(mode="eval")` + 节点白名单，禁用属性访问、导入、lambda、推导式、双下划线标识符；生成前还有一遍静态校验，非法脚本根本不会写进产物。

**为什么**：Hoppscotch 用 QuickJS 沙箱跑前后置脚本，能力完整但引入了一个 JS 引擎的依赖与攻击面。我们真正需要的是「登录拿 token → 带 token 调接口 → 从响应取 id 给下一个接口」这条依赖链，不是图灵完备的脚本语言。受限 DSL 用几十行 ast 白名单就能覆盖这些场景，且和项目已有的「控制流 ast 白名单、拒绝 eval」安全口径一致。

**取舍**：写不了复杂逻辑（循环、条件分支、自定义函数），这是有意的——复杂场景应该生成 pytest 脚本自己改，而不是塞进 DSL。脚本里 `set` 的值、变量池的值都会写进 `interface_manifest.json` 和生成脚本，所以界面明确提示「勿填长期凭据」，凭据仍走 `auth_config` 的脱敏通道。规则源码 `script_sandbox.RUNTIME_SOURCE` 同时注入生成脚本和供 Python 侧校验，避免两边规则漂移。
