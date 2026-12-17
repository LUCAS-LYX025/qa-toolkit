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

## 17. 复制 vs 引用：集合资产的两个语义，先写清再实现

**决策**：接口集合导出/导入时区分「复制」与「引用」：复制是快照，改了不影响源；引用跟随源变化，源被删除时置灰但保留记录。当前实现只支持快照语义，引用语义先写进设计，避免集合 JSON 格式返工。

**为什么**：对标 MeterSphere 的场景步骤——它明确区分这两种语义，且导出时有「保留引用关系」开关。真实需求是「接口改了，集合自动跟随」；如果一开始只按快照设计 JSON，以后加引用要改格式和所有导入导出路径，成本远高于现在留好扩展位。

**取舍**：引用会带来"源数据被删后集合还能不能跑"的问题，我们选择置灰保留、不自动删除——审计场景里"当时的用例长什么样"比"现在还能不能跑"更重要。

## 18. 扩展点 = 我们的插件体系

**决策**：不引入 PF4J / SDK / 插件市场，扩展能力全部走注册中心的 `register_*`：新增鉴权、导出格式、代码片段语言、测试方法都是注册一个 spec，不改 core 和页面。

**为什么**：MeterSphere 用 PF4J + `AbstractProtocolPlugin` + FormCreate JSON 描述 UI 来支持第三方扩展，这是平台型产品的必然选择——它要接 TCP/gRPC/JIRA 等无数外部系统。我们是本地单体工具，用户就是开发者，"改代码提 PR"比"装插件"更直接。注册中心已经提供了同构的扩展能力，只是没有市场化和标准化打包。

**取舍**：扩展点的 discoverability 靠 `DESIGN.md` 和 `CONTRIBUTING.md` 里的示例，不靠 UI 插件列表。代价是普通用户看不到可扩展清单，但这本来也不是目标用户群。

## 19. 调度 / 执行 / 报告三层边界

**决策**：`TaskRunCenter` 只负责调度与审计（提交、状态、日志、验收、签字），`api_test_core` 生成并执行测试脚本，`report_generator` / `api_automation_registry` 负责报告与导出。三层之间只通过数据字典传递，不互相调用内部函数。`failure_categories.py` / `run_history.py` / `notification.py` 是横切工具模块（前两者为纯函数与纯文件 IO，notification 只做单次出站 POST 且失败静默），被执行层（结果归类、历史落盘、完成通知）和报告层（分组渲染、趋势）共同消费，不算跨层调用。

**为什么**：MeterSphere 把 Task Runner 和 Result Hub 拆成独立组件，用 Kafka 承接结果——这是分布式平台的做法。我们不需要拆进程，但在代码层面保持同样的边界：调度层不该知道 pytest 怎么跑，执行层不该知道报告长什么样。

**取舍**：目前三层在同一进程、通过 session_state 和返回字典通信，没有消息队列。代价是执行结果大时要靠截断 preview 存审计日志——为此签字指纹特意用完整结果的 SHA-256，避免截断导致内容变更检测失效（见验收签字章节）。

## 20. 签字后的内容变更：重新验收而非静默通过

**决策**：签字时固化「完整结果指纹 + 验收报告指纹」，之后任一变更都在签字卡上标记「需重新验收」；撤销签字后清空指纹，重新验收才能再签。

**为什么**：MeterSphere 的「重新提审」机制——用例内容一变，评审状态自动回退——是它最值得学的状态设计。我们原来签字是终态，产物改了签字还显示有效，这在交付治理上是漏洞。用指纹比对替代状态回退，不需要引入完整工作流状态机。

**取舍**：指纹只检测"变了"，不解释"变了什么"；具体差异由接口 Diff / 需求追踪矩阵去看。另外通过率阈值只做展示和提示，不自动阻止签字——自动化通过率不是交付质量的唯一依据，最终责任在签字人。

## 21. 失败是一等公民：归类 + 归因语义

**决策**：失败结果按规则 first-match 归类（超时/连接/4xx/5xx/脚本/断言/环境），状态语义对齐 Allure：`failed`=断言失败（产品缺陷）、`error`=请求/脚本/环境异常（测试缺陷）。归类规则内置可覆盖，新增 `failure_categories.py`。

**为什么**：Allure 最强的不是图表而是失败治理——10 个失败里 8 个是同一错误时，平铺列表没有信息量。failed/broken 的归因区分直接决定「是产品问题还是我们自己的问题」，这在验收签字时是关键判断依据。

**取舍**：存储状态值仍用 `passed/failed/error`（不引入 `broken` 新值），避免波及 JUnit 导出、统计口径等十几个消费点；语义差异用报告展示层表达。脚本运行时错误从 `failed` 纠正为 `error`——它本来就是测试自身问题。

## 22. 历史用 JSONL 滚动，不用数据库

**决策**：执行历史追加到 `workspace/reports/case_history.jsonl`（`run_history.py`，保留最近 50 次），回归/修复/Flaky 标记和通过率趋势都从这份文件算。

**为什么**：Allure 用 history 目录拷贝串联历史，零依赖就能回答「质量在变好还是变坏」。我们的场景同样只需要最近几十次的对比，JSONL append + 滚动裁剪完全够，且天然可审计、可 diff。

**取舍**：Flaky 判定与 Allure 对齐（状态翻转 ≥2 次才算，一次失败不算），但历史只有 50 次且单机不区分环境——跨环境同名用例的历史会混在一起，当前接受。历史记录失败不影响执行结果本身（try/except 兜底）。

## 23. 链接模板：配置一次，单号到处可点

**决策**：`issue_url_pattern` / `tms_url_pattern`（`{}` 占位符）进环境配置，用例填 `issue` / `tms` 单号，结果与报告自动渲染链接。只做字符串替换，不解析 URL。

**为什么**：Allure 的 `allure.link.issue.pattern` 用同样语义统治了整个生态。qa-toolkit 已经能对接禅道/JIRA/TAPD/云效，缺的正是「单号 → 可点链接」这最后一厘米。

**取舍**：模板放环境级（不同环境可能连不同缺陷库），顶层可全局默认；不自动调缺陷系统 API 拉取状态——那是 tracking 适配器的职责，报告只负责「能点过去」。

## 24. 契约断言：Schema 进配置，DSL 只留引用

**决策**：结构化断言新增 `schema` 来源（对标 Bruno 的 jsonSchema 断言）。Schema 本体放 `config.assertion_schemas`（按 `schema_{序号}` 索引），编译出的 DSL 行只有 `expect json_schema_errors(response_body, "schema_N") == ""`——校验函数是白名单函数，运行时用 `jsonschema` 库、缺失时内置精简校验兜底。

**为什么**：契约测试是行业趋势，也是断言能力里唯一的真空白。但 JSON Schema 轻松上千字符，塞进 DSL 行会撞 1000 字符/行上限；「配置携带数据、脚本只留短引用」既保住单行约束，又完全复用 ast 白名单沙箱，安全面零扩大。

**取舍**：Schema 校验错误只返回摘要文本（截 300 字符），不做逐路径错误树；`jsonschema` 从传递依赖转正（requirements 显式声明），避免某天依赖树抖动导致契约断言静默失效。

## 25. 集合即目录：YAML 可 diff，Git 即评审

**决策**：接口集合新增「目录化导出」——ZIP 内 `interfaces/NNN-名称.yaml` 每接口一文件 + README 索引 + collection.yaml 元数据（对标 Bruno「集合即文件夹」）。导入侧 YAML/ZIP 与 JSON 等价。

**为什么**：单个集合 JSON 的 diff 是噪音，接口变更没法 review。你的用户是 PM+开发者，接口资产进 Git 评审是高频链路；纯文本 YAML 让「改了哪个接口的哪个字段」一眼可见。

**取舍**：导出仍是「一键产物」而不是强制工作区结构——JSON 集合保留为默认（机器友好），YAML 目录作为并行出口（人友好）。不做双向实时同步目录（那是 Bruno 桌面端的形态）。

## 26. CLI 与数据驱动：复用执行通道，不造第二内核

**决策**：`python -m qa_toolkit.cli run 集合 --junit out.xml` 只是「解析 → 生成 → 执行 → JUnit」的薄包装，退出码 0/1/2；数据驱动 CSV 在生成期按行展开用例（每行一组 `iteration_vars`，运行时覆盖变量池）；`stop_on_failure` 在 requests 脚本循环里跳过剩余用例。

**为什么**：Bruno CLI 证明了「CI 一条命令」是接口工具的及格线。生成的 `run_interfaces.py` 本就可独立跑，缺的只是体面入口。CSV 迭代复用 Collection Runner 的心智；执行流控制回应「链式用例前缀失败后继续跑是浪费」。

**取舍**：`stop_on_failure` 只在 requests_script 模式生效（pytest/unittest 用例相互独立，跳过语义不成立）；跳过记为第四状态 `skipped`，不计入通过率分子分母，仅展示。CSV 迭代上限 50 行、展开后 300 用例，防止单机被数据驱动打爆。

## 27. jq 子集：自写受限解析，不引新依赖

**决策**：断言与提取新增 `jq` 来源，支持 `.field` / `[0]` / `["key"]` 路径 + `length`/`keys`/`first` 等管道函数。解析器和运行时函数都写在 `script_sandbox.RUNTIME_SOURCE` 里，编译期（`assertion_rules._validate_jq_expression`）与运行期用同一套 token 白名单。路径 ≤30 段、管道 ≤5 段、表达式 ≤500 字符。

**为什么**：Cometa 把 jq 作为响应、变量、数据库结果的统一查询语言，这是它最有技术含量的设计。qa-toolkit 的 `json_path` 只能走简单点路径，无法表达「取数组长度」「取 keys」这类常见需求，补上 jq 子集能把现有断言链条拉开代差。

**取舍**：评估过 `jmespath`，但它语法与 jq 不同（用户填的还是 jq 表达式），编译型 `jq` 包又违背零新依赖原则，所以自写受限解析。只支持无分组、无递归、无用户函数的子集——`__import__` 之类的管道函数在编译期就被拒，安全面不扩大。

## 28. 控制粒度下沉到用例，不做 BDD 步骤库

**决策**：用例清单每行支持 `enabled` / `continue_on_failure` / `timeout` / `skip_if` 四字段；`enabled` 在生成期过滤，其余在运行期生效。响应快照用 `response_example` 之外的独立 `snapshot` 基线做结构化 diff（`ignore` 按字段名忽略动态值）；执行完成通知走 `run_tests` 统一出口的 webhook（一次 POST 兼容企微/钉钉/飞书）。

**为什么**：Cometa 的控制粒度在「步骤」而非「用例」，但它是 UI 自动化平台、步骤自带截图/超时语义；接口工具的一条用例就是一个原子 HTTP 事务，「用例级」已经是正确粒度。把它的步骤级控制平移过来只会制造无意义的复杂度。响应快照是视觉回归在接口场景的正确映射；通知是本地工具最后一个自动化断点。

**取舍**：`continue_on_failure` 与 `stop_on_failure` 共存时，只有不带例外标记的失败才触发阻断（例外用例失败会被计数但不阻塞）；`skip_if` 复用受限 DSL 而不是新造条件语法；webhook 失败永远静默，通知链路不承载任何执行正确性。`snapshot` 的 diff 只输出前 10 条摘要，不做逐路径树。

## 29. 敏感变量与一次性口令：复用现成依赖

**决策**：`secret_` 前缀 + `enc:` 密文的变量在注入请求前用 Fernet 解密（密钥走环境变量 `QA_TOOLKIT_SECRET_KEY`），报告、附件与通知摘要强制遮盖明文；`fake()` / `fake_regex()` / `totp()` 进 DSL 白名单，复用已在依赖清单里的 Faker 与标准库 hmac/base32。

**为什么**：Cometa 的 AES 加密变量与 MFA 步骤提醒我们，测试工具里 token 和验证码必须有安全落点。qa-toolkit 已有凭据脱敏，但变量池里的敏感值此前是明文；数据生成器工具页已有 Faker 能力却没接进接口自动化——两组能力都在家门口，接上即可。

**取舍**：不引入 `pyotp`（标准库就能实现 RFC 6238）；`fake_regex()` 只按正则语法生成、不执行正则，分组和断言直接拒绝，避免 ReDoS；未配置密钥时密文原样注入而非报错——本地工具不会因为安全配置缺失而完全跑不动，但会在文档里写清后果。

## 30. 轮询断言：确定性优先，显式才重试

**决策**：用例新增 `poll` 字段（`expression` / `interval_ms` / `max_attempts` / `timeout_ms`），默认空——不配置就是「一次请求一次断言」。配置后收到响应若表达式未成立，按间隔重发请求直到满足/超时/次数用尽；表达式走受限 DSL 校验，间隔 100-5000ms、次数 1-30、超时 1-60s 全部钳制。

**为什么**：Playwright 的 web-first assertions 把「断言早于就绪」的竞态从根上消除了；接口场景的等价痛点就是异步任务——提交后要轮询任务状态。与其让用户手工反复跑，不如把轮询做成一等配置。

**取舍**：不默认开启重试（现有 `retry_times` 已被有意钳制为 0，保持确定性语义）；轮询只重发请求、不复制断言规则——最终断言仍由原有断言链执行，所以「轮询条件成立但断言失败」依然能被正确报告。

## 31. 执行过程留痕：结果之外还要有过程

**决策**：每条用例落 `attachments/<case_id>_trace.json`，按 setup / request / assertion / teardown 四阶段记录耗时、摘要、请求与变量快照、断言逐条结果；敏感值经 `mask_secrets` 递归遮盖。报告详情按阶段展开，`trace_path` 指向完整 JSON。

**为什么**：Playwright Trace Viewer 把「失败现场」变成可交互时间机器，解决了 CI 失败无法复现。接口场景不需要 DOM 快照和时间轴，但「哪条断言挂了、当时变量是什么、前置脚本改了什么」同样关键——失败附件只有请求/响应原文时，这些全靠猜。

**取舍**：不做 UI 时间轴、胶片条、DOM 快照；产物是纯 JSON 分阶段记录，浏览器/报告层直接渲染即可。Trace 不影响通过判定，只做诊断。

## 32. 标签、环境矩阵与 HAR 回放：复用现有结构

**决策**：`tags` 支持 `@tag` 写法并统一小写；CLI 加 `--grep/-g` 与 `--grep-invert/-G`（标签命中 + 正则双语义）。`--envs` 逐环境执行同一集合，`merge_environment_results` 汇总总数并保留每环境明细。`replay` 子命令按 HAR entries 顺序回放，录制响应作为 `expected_response` 基线（严格模板可比对整包）。`bundle-report` 把 HTML + 附件 + JUnit + 结果 JSON 打成自包含 zip。

**为什么**：Playwright 的 projects 矩阵、@tag、HAR routeFromHAR、blob 报告合并，都是「一份资产多种运行方式」的成熟设计。qa-toolkit 早有多环境配置和 HAR 导入，只缺批量执行、筛选和产物化的最后一公里。

**取舍**：环境矩阵在 CLI 串行跑（单机工具并发收益有限、报告合并复杂）；HAR 回放不引入 `route.mock` 拦截器，用「录制响应做断言基线」实现等价的确定性；报告 zip 不内置 viewer，直接归档现有 HTML。

## 33. 用例级状态隔离：默认干净，不隐式继承

**决策**：运行时变量池在每个用例开始前重置到初始快照（`config.variables` + 环境/集合变量）加本用例 `iteration_vars`；`requests.Session` 按用例新建，用例结束关闭。跨用例传值改为显式 `carry_over: ["token"]`（用例结束时写入传递袋、下个用例开始时恢复），`reuse_session: true` 才复用传入的会话（cookie 链）。生成配置 `state_isolation: false` 保留旧的全进程共享语义，仅作迁移期兼容。

**为什么**：Cypress 把 `testIsolation` 设为默认，是它稳定性口碑的基石。此前 `VARIABLES` 是模块级单例、跨用例累加，前置脚本写的 token 会泄漏给后续用例——「顺序执行才过、单独跑就挂」的风险一直存在，而且失败归因会把它误判成产品缺陷。这条改动是 Cypress 轮里唯一必须做的 P0。

**取舍**：显式传值比隐式继承多写一行配置，但换来确定性：每条用例可以独立重跑、打乱顺序、按标签筛。传递袋只在当前进程内存活，不落盘、不跨运行；`secret_` 变量同样可显式传递，报告侧仍然遮盖。

## 34. 断言级可重试：只对幂等读取重试

**决策**：结构化断言规则新增 `retry: {max_attempts, interval_ms}`。编译期给可重试行打 `# @retry:次数,间隔` 标记，运行时把标记行连同下一条断言拆成独立重试单元，其余后置脚本顺序不变。断言失败时按间隔重发请求再断言，次数钳制 2-10、间隔 50-2000ms；`script` / `variable` 来源在生成期拒绝声明 retry，非 GET/HEAD/OPTIONS 的写操作只评估一次。

**为什么**：Cypress 的 retry-ability 把「断言早于就绪」的竞态从根上消除了。上一轮的 `poll` 是**用例级**轮询，这一轮把重试下沉到**断言级**。但有个关键差异必须讲清：Cypress 重试的是 query + 断言整条链，DOM 会随时间变；接口响应对象一旦返回就是固定的，重复断言同一个响应毫无意义——所以这里的「重试」必须伴随重发请求，本质是把 poll 的粒度做细。两者可共存，但文档建议二选一，避免把重试预算翻倍。

**取舍**：重发请求只发生在重试单元里，且写操作被挡住，`POST /orders` 不会因为一条断言被重复提交。重试次数与最终响应写进 `*_trace.json` 的 assertion 阶段，便于事后判断「等了多久、重发几次」。

## 35. 请求级断言、夹具 stub 与失败现场

**决策**：用例新增 `assert_requests`（method + path glob 匹配本次执行发出的请求，断言调用次数 / query / body jq）与 `stub`（生成期 `fixtures` 落 `fixtures/` 子目录，执行期仅在路由白名单内返回夹具响应，默认关闭、`StubResponse` 提供最小响应接口）。生成配置加 `auth_validate` + `auth_retry`，前置脚本后校验登录态、失效自动重跑一次。失败归类补内置 `CATEGORY_HELP` 修复建议链接（报告里可点），`bundle-report --trace-policy all|failed|none` 控制只归档失败/重试用例的 trace 附件。

**为什么**：Cypress `cy.wait('@alias')` 的价值是「断言因而非果」；`cy.fixture()` 的价值是一个字段就能把真实响应换成固定数据；错误面板的 Learn more 是把诊断与修复缝在一起的最低成本做法。这三件事都不需要浏览器，能直接映射到接口自动化。

**取舍**：明确不做 MITM 拦截——执行期代理 + 证书的风险和体积远超收益，轻量请求级断言 + 独立 Mock 服务（已有）已经够用。stub 有三道护栏：默认关闭、必须白名单路由、夹具名必须随本次生成提供，且命中记录写进 `REQUEST_LOG` 并标 `stubbed`，报告里看得见「这条是假响应」。排查口径统一收进 `docs/retry-and-flaky.zh-CN.md`：断言重试 / 用例轮询 / 手工重跑三层语义、Flaky 排查配方与明确不支持清单，避免团队各按各的理解配重试。

## 36. 报告渲染交给 TypeScript：只换边界，不换架构

**决策**：新增 `web/report-viewer/viewer.ts`（类型化渲染）与零 npm 依赖构建 `build.mjs`——用 Node 22 内置的 `module.stripTypeScriptTypes` 剥离类型，把结果内联进 `shell.html`，产出 `src/qa_toolkit/reporting/viewer/report_viewer.html` 随包发布。Python 侧 `reporting/report_viewer.py` 只做一件事：把 `results.json` 与 `*_trace.json` 内联进 HTML，处理 `</script>` 转义与非有限数值，模板缺失时返回空串降级。CLI 新增 `report-viewer` 子命令；`bundle-report` 把查看器写进 zip，顺带补上原先「HTML exporter 依赖 `html_bytes` 被跳过、zip 里其实没有 HTML 报告」的实现偏差。旧 `report_generator.py` 的静态 HTML 通道并行保留，不替换。

**为什么**：这段活本来就该在浏览器里做。`report_generator.py` 用 Python f-string 拼 500+ 行 HTML、交互靠内联原生 JS，数据烘焙死在字符串里；想加搜索、折叠、四阶段时间线、修复建议跳转，都得继续在 Python 里拼字符串。而数据契约现成：`results.json`、四阶段 `*_trace.json`、`help_url` / `help_hint`。产物是单文件、内联 CSS/JS/数据、双击即开、离线可用、用户零安装——不引入 Node 运行时（构建产物已提交，`pip install` 的用户不需要 Node），不改 Streamlit，不碰既有测试套件。查看器提供统计卡、状态/文本/标签筛选、用例详情、四阶段轨迹时间线、失败归类与修复建议链接、环境分组。

**取舍**：明确不做两件事。① 全量换 TS 前端：要重写 `streamlit_app.py`(744 行) + `ui/pages`(17573 行) + `ui/components`(4150 行) ≈ 2.25 万行，还要清理 core 里 4 处反向 Streamlit 依赖、从零新建 HTTP API 层、把 103 处 `st.rerun()` 与约 397 个 `session_state` key 换成类型化状态机；真正痛的是交互模型（整页 rerun、`st.fragment` 0 处、i18n 靠 monkey-patch）而不是渲染性能，全量重写不划算。② Go/Rust 重写执行内核：现有架构本来就是「Python 生成 → 子进程 → stdout 逐行 `CASE_RESULT::<json>` → Python 归并」，全量复刻 DSL 沙箱约 2500 行且必然语义漂移，垂直切片 `--mode native` 留到「CI 免装 Python」成为硬需求时再做。当前最贵的成本其实与语言无关：site-packages 实测 1004.8 MB，其中 583 MB 是源码零引用包；没有 `pyproject.toml`，Dockerfile 只 COPY 源码不安装包，镜像里 CLI 跑不了；CI 没有 workflow 跑 pytest。拆依赖、补打包入口、加 CI 测试，收益都远大于换语言。完整数据与排序见 `docs/architecture-review.zh-CN.md`。

**安全**：查看器对用户数据一律 `escapeHtml`，`help_url` / `issue` / `tms` 只接受 http(s) 开头才渲染成可点击链接；内联 JSON 用 `<\/script` 防止提前闭合，NaN / Inf 清洗为 null，trace 读取带数量与体积上限。

## 37. 依赖分层、打包入口与 CI：与语言无关的那一步

**决策**：把一份喂四张嘴的 `requirements.txt` 拆成三层——`requirements-core.txt`（CLI 执行链，实测 74 MB）、`requirements-ui.txt`（`-r core` + Streamlit 与 17 个工具页）、`requirements.txt`（`-r ui` + pytest，兼容原有命令）。删掉 13 个源码零引用包：matplotlib / seaborn / opencv-python / scikit-image / pymupdf / pdf2image / SQLAlchemy / mysql-connector-python / xlrd / xlwt / XlsxWriter / tqdm / psutil。新增 `pyproject.toml`：src 布局、`console_scripts` 入口 `qa-toolkit = qa_toolkit.cli:main`、可选依赖 `ui` / `dev`、包内数据（查看器 HTML、i18n 词库、prompt YAML）。`api_test_core.py` 顶层的 `import pandas` 改为 3 处按需懒加载，`_is_empty_value` 改成不依赖 pandas 的标准库判断；`report_generator.py` 删掉一行从未使用却让 CLI 间接强依赖 Streamlit 的 `import streamlit as st`。Dockerfile 由「只 `COPY src/`」改为 `pip install --no-deps .`（并去掉服务已删包的 poppler / libgl1 apt 层），镜像里终于能跑 `python -m qa_toolkit.cli`。CI 新增 `tests.yml` 在 PR / master push 跑全量 pytest 并冒烟 `qa-toolkit --help`；`codeql.yml` 由单语言改成 `matrix.language: [python, javascript-typescript]`。`.gitattributes` 把生成的查看器 HTML 标 `linguist-generated`、TS 源码标 `linguist-detectable`，让 GitHub 语言统计反映真实源码构成而不是构建产物。

**为什么**：上一节末尾列的三件事才是这个项目真正贵的成本，换什么语言都解决不了——site-packages 实测 1004.8 MB，其中 583 MB 是零引用包；没有打包入口，Dockerfile 里 CLI 根本导入不了包；81 个测试文件没有一个 workflow 跑。全量换 TS 前端要重写 2.25 万行，Go/Rust 换执行内核要复刻 2500 行 DSL 沙箱且语义漂移，而这三步的收益是立刻可量化的：CLI 核心从 134.7 MB（被一行顶层 pandas 拖累）降到约 5 MB 的纯 requests + PyYAML 依赖，容器与 CI 不再装 1 GB。架构师视角下，**先解耦与砍依赖，再谈换栈**；否则任何新语言都只能挂在现有这坨依赖上。

**取舍**：`pandas` / `openpyxl` 保留在 `ui` 层，因为 Excel 导入与模板下载是真实工具页功能，只是不该成为 CLI 核心的启动成本——所以改成「调用时才 import」，缺包时 `parse_excel` 会给出友好错误而不是让整个模块加载失败。`tests.yml` 装的是全量 `requirements.txt` 而不是 core，因为全量测试里有 18 处 `AppTest` 与若干 `pandas` / `PIL` / `reportlab` 引用，只装 core 跑不全；core 的价值在 CLI / 容器 / 未来「CI 免装 Python」场景，不在测试机。明确不做：把 17 个工具页拆成独立包、引 setuptools-scm 动态版本、为「CI 不装 Python」现在就写 `--mode native` 内核。**「多阶段 Docker 目标分离 UI/CLI」这一条后来变成硬约束并已落地**，见第 38 节。完整数据与排序见 `docs/architecture-review.zh-CN.md`；回归锁在 `tests/test_engineering_baseline.py`，防止依赖分层与打包入口被改回去。

## 38. 安全基线、CodeQL triage 与容器多阶段收口

**决策**：把架构审视报告第二节第 5 项与第五节「剩余工程项」一次性收口，四件事一起做。

1. **依赖漏洞系统化处理**。GitHub 上 26 条 Dependabot 告警全部是 2026-11-30 的旧快照，`manifest` 都指向合并前的单文件 `requirements.txt`；其中 `mysql-connector-python` / `tqdm` 对应的包已在第 37 节删除，GitHub 重新扫描后自动关闭。其余 8 个包升到各自告警的最高 patched 版本：`requests==2.33.0`、`urllib3==2.8.0`、`pycryptodome==3.19.1`、`streamlit==1.54.0`、`pyarrow==23.0.1`、`pymysql==1.1.1`、`pytest==9.0.3`（`cryptography` 后由 dependabot 升到 50.0.0，见第 39 节）。四处声明（`requirements-core.txt` / `requirements-ui.txt` / `requirements.txt` / `pyproject.toml` 的 dependencies + ui + dev）保持一致，并由 `SECURITY_VERSION_FLOORS` 回归锁防止降级。新增 `.github/dependabot.yml`（pip + github-actions，每周一组 PR），把「靠人工翻 alerts」变成持续机制。
2. **CodeQL 对 TS `innerHTML` 的 triage**。核查结论是**该告警从未真实存在**：`javascript-typescript` 分析确实运行过（合并提交上 `results_count=0`），全量 17 条 code-scanning 告警全是 `py/*` 且已 fixed / dismissed。`viewer.ts` 的 `innerHTML` 拼装的是经 `escapeHtml()` 转义的片段，链接经 `safeUrl()` 只放行 http(s)，内联 JSON 另由 `_json_for_html()` 防 `</script>` 提前闭合。因此不补 `security-extended` 抑制例外（无告警可抑制），改为把防护变成**构建期可验证约束**：`build.mjs` 新增 `assertNoUnsafeMarkup()`，用最小 DOM stub 真实执行渲染函数喂恶意 payload，破坏转义即构建失败（已做负向验证：把 `escapeHtml` 改成直通后构建确实报错）。另加 `.github/codeql/codeql-config.yml` 排除生成的查看器 HTML，并用回归测试锁住产物里的防护函数。
3. **Dockerfile 本地构建验证 + 真 bug 修复**。启动本机 Docker daemon 后第一次真正构建 #516 的 Dockerfile，发现非 root 运行时 `import qa_toolkit.paths` 抛 `PermissionError`：`pip install .` 后 `PROJECT_ROOT` 指向只读的 `/usr/local/lib/python3.12`，而 `paths.py` 在 import 阶段就 `mkdir`。后果是 `api_test_core` 无法导入，镜像里 `run` / `replay` / `bundle-report` 实际全跑不了（`--help` 因延迟导入才侥幸正常）。修复：`QA_TOOLKIT_ROOT` 环境变量让运行时数据落到可写的 `/app`，`ensure_directories()` 对只读文件系统容错、不再阻断导入；保留 `monkeypatch.setattr` 兼容性（目录列表改为按名字动态取 `globals()`）。
4. **容器多阶段与 GHCR 缓存隔离**。`Dockerfile` 拆成 `base` → `deps-core` → `deps-ui` → `cli` / `ui`：`cli` 不装 apt、不带 assets，实测 321 MB；`ui` 是最后一个 stage（默认 target），保留 OCR、字体与作者头像所需图片，1.45 GB（旧单target 基线 1.64 GB）。所有 `COPY --chown=app:app` 替代旧版 `chown -R app:app /app` 产生的 107 MB 独立层；`.dockerignore` 排除 12 MB 演示截图与 macOS 版 tesseract 二进制。`publish-ghcr.yml` 用 matrix 分别构建两个 target，`cli` 镜像加 `-cli` 后缀不抢占 `latest`，并按 `scope=${{ matrix.target }}` 隔离 GHA 缓存——两个 target 依赖层差异大，共用 scope 会互相覆盖。修正审视报告初版「`mode=max` 缓存分层仍未做」的不准确表述：workflow 早在 PR #504 就带 `cache-from/to: type=gha,mode=max`，真正缺的是按 target 分 scope。

**为什么**：这四项里只有「本地构建验证」挖出的权限 bug 影响真实功能，其余三项的前提都需要先核查再动手——CodeQL 告警不存在，26 条告警是旧快照，GHCR 缓存早已存在。若照单全收地「消除告警 / 加缓存 / 删 assets」，会做出三处无收益改动并漏掉真正让容器 CLI 不可用的缺陷。**先验证前提，再决定改什么**，比按清单打勾更重要。

**取舍**：`assets/fonts/PingFang.ttc`（74 MB）保留在 `ui` target——审视报告初版称「报告生成要用中文字体」并不准确（PDF 报告用的是 reportlab 内置 `UnicodeCIDFont("STSong-Light")`），真正读它的是图片水印工具，且有系统字体回退链；但删掉会让水印在干净容器里退化，收益不抵风险，因此只把截图与 macOS 二进制排除。`cli` target 完全不带 assets 是安全的，因为接口自动化执行链不引用 `FONTS_DIR` / `IMAGES_DIR`。不引入 BuildKit 多平台交叉编译（QEMU 会显著拖慢 CI）、不改 `pyproject.toml` 的 `version`（发版另行决定）。本地构建验证：两个 target 均构建成功，CLI 六子命令全部 OK、非 root 可写 `/app/workspace`，UI 健康检查返回 200。回归锁在 `tests/test_engineering_baseline.py` 与 `tests/test_viewer_xss_hardening.py`。

## 39. 回归锁不能挡住正常升级：cryptography 50 那次误报

**决策**：把 `test_pyproject_extras_match_security_floors` 从「pyproject 必须恰好等于 `SECURITY_VERSION_FLOORS` 里的版本」改成「pyproject 与 requirements 同版本，且都不低于下限」。

**背景**：dependabot 按配置提了 `cryptography 48.0.1 → 50.0.0` 的 PR，`requirements-core.txt` 和 `pyproject.toml` 都改了，两边一致，逻辑上完全正确。但 `Tests` workflow 红了：

```
AssertionError: pyproject.toml 里 cryptography 未同步到 48.0.1
FAILED tests/test_engineering_baseline.py::test_pyproject_extras_match_security_floors
```

**为什么**：那条测试断言的是「pyproject 里必须出现 `"cryptography==48.0.1"` 这个字符串」，而 48.0.1 正是 `SECURITY_VERSION_FLOORS` 的值。设计意图是「四处声明保持一致」，实现却成了「必须等于安全下限」——于是**升到更高版本反而失败**，把下限当成了上限。这是测试语义写错，不是 50.0.0 的兼容性问题：本地装 50.0.0 跑全量，935 passed。

**改法**：

- 新增 `_pyproject_versions()`，解析 `pyproject.toml` 里所有 `pkg==x.y.z` 声明。
- 断言拆成两条：`pyproject[name] >= SECURITY_VERSION_FLOORS[name]`（不低于下限）与 `pyproject[name] == declared[name]`（与 requirements 同版本）。
- 下限常量不动——`cryptography` 的安全下限仍是 48.0.1，50.0.0 只是当前选用版本，两者语义分开。

**取舍**：`SECURITY_VERSION_FLOORS` 表达「最低安全要求」，requirements / pyproject 表达「当前使用版本」。混成同一个数会导致「一升级就失败」，也削弱了 compatibility 检查本身的意义。改完做了负向验证：把 `pyproject.toml` 单独改回 48.0.1，两条测试都按预期报错（另一条是既有的四处声明一致性检查），说明锁没有退化成「永远通过」。

**验证**：`cryptography==50.0.0` 下全量 935 passed；负向验证 2 failed / 16 passed。


## 40. 对标五库的造数闭环：只取闭环与表达，不取模型

**决策**：对标 SDV / Faker / audiocraft / distilabel / easy-dataset 五个仓库，落地六项——造数据三件套修饰符、生成后质量体检、字段模板与主键校验、LLM 评测集导出、README 推广位、复杂工具独立深度文档。明确不做 ML 合成模型、LLM 管线、模型评测/双盲、桌面客户端打包。

**为什么**：这五个仓库的共同点是「单点做深 + 强推广」，而 QA Toolkit 是 17 个工具聚合，路线不同。真正值得抄的是它们的**闭环和表达**，不是功能广度——SDV 的 `fit → sample → evaluate_quality` 闭环、Faker 的 `unique/optional/valid` 修饰符、easy-dataset 的徽章墙/案例墙都是零依赖或低依赖就能借的；而 ML 合成模型会把第 37 节刚砍掉的重依赖装回来，桌面打包违背「不为分发多加一个运行时」，模型评测和双盲是数据集银行的活，都不是 QA 工具箱的活。

**实现方式与取舍**：

1. **修饰符走声明式白名单，不做任意代码执行**。`valid` 只放行 8 种规则（startswith/endswith/contains/regex/min_length/max_length/numeric/nonempty），正则限长 128 字符防灾难性回溯——和第 19 节前后置脚本拒绝 eval 是同一条安全线。超采样后过滤而不是边生成边判定，候选耗尽抛 `ModifierOverflowError` 而非静默少给，避免「要 50 条不重复手机号只给 43 条」这种难查的问题。
2. **质量体检零新增依赖**。只算唯一性、空值率、长度分布与综合评分，不引入 SDV 的统计模型——要的是「这批数据能不能用」的快速反馈，不是科研级保真度。
3. **字段模板与场景机制互不干扰**。新增独立 `core/field_schema.py`，在场景生成结果上做校验，不动原有 `generate_test_dataset` 的大 if-elif；约束校验和造数解耦，用户也能只对已有数据跑校验。
4. **LLM 导出做成纯转换函数**。`core/dataset_formats.py` 只做「记录列表 → 目标格式字符串」，不碰 UI 和生成逻辑，三种格式（JSONL / Alpaca / ShareGPT）都是确定性映射。
5. **界面规则与核心白名单同源**。规则映射提成模块级 `VALID_RULE_LABELS`，下拉项走 `format_func` 翻译（此前硬编码中文，英文界面下选项不翻译）；回归锁断言 UI 暴露集合 == 核心 `_VALIDATORS`，以后核心加了规则 UI 漏了直接 CI 失败。

**验证**：全量 995 passed（累计新增 51 条回归锁：功能 / 文档一致性 / 工具内嵌说明）。文档四件套（README 中英对照表 / 怎么选 / 能力表 / 已完成清单）与对标表同步补齐；中英演示文档、MANUAL、CONTRIBUTING、security 文档的数量口径一致。

## 41. 对标 Keploy / gotests / qodo-cover：只取确定性、模板化与闭环留痕

**决策**：本轮只落地三项——回放噪声字段、用例生成模板参数、生成质量体检与尝试记录。明确不做 eBPF/系统 hook 抓包、不做托管 Mock Registry、不生成 Go 测试代码、不引入 AGPL 代码、不在 CI 跑真实模型、不接代码覆盖率采集。

**为什么**：三个仓库的共同点不是“功能多”，而是把可信度做成机制：Keploy 用噪声字段和严格生命周期消除回放 flaky；gotests 把生成逻辑拆成解析 → 模型 → 模板 → 输出，并把模板参数当一等公民；qodo-cover 把生成变成「生成 → 执行 → 校验 → 回滚 → 留痕」的闭环。QA Toolkit 的瓶颈不是缺模型，而是生成物**有没有可重复验证的契约**、参数改了要不要动代码、失败之后能不能查。这三点都能增量补，不需要新运行时。

**实现方式与取舍**：

1. **噪声字段走显式声明，不做自动猜测**。新增 `core/noise_fields.py`，路径用点号加 `*` 通配，最多 50 条、单条 200 字符；命中值替换成哨兵 `__QA_TOOLKIT_NOISE__`，生成脚本的 `compare_response()` 跳过该值但**仍然要求字段存在**。这比“整段删字段”安全：避免时间戳没了也被判通过。CLI `--noise-field` 与 UI 文本域共用同一套归一化，配置进 manifest / 产物签名，改了就触发旧产物过期。没有引入 Keploy 的流量捕获，因为那需要内核 hook，且与第 32 节「HAR 导入 + 录制响应做基线」的取舍冲突。
2. **模板参数只做附加约束，不覆盖内置变量**。`prompt_registry.normalize_template_params()` 接受 JSON 对象/字符串，拒绝 `requirement` / `style` 等保留键，限制 20 项、单值 500 字符；`generate_testcases(template_params=...)` 在一次调用内注入，异常路径也用 `finally` 清空，避免串扰。YAML 与内置兜底模板都加 `{template_params_text}` 占位符。这里借鉴 gotests 的 `-template_params`，但不做 Go AST 解析和 7 套模板集——QA Toolkit 的生成对象是需求文本，不是源码函数签名。
3. **质量体检是静态判据，不是覆盖率代理**。`core/test_case_quality.py` 只算必填字段、重复 ID/名称、完全重复签名、优先级/类型分布与唯一值占比，给 0–100 分；失败也写 `status=failed` 的尝试记录，下载 JSON 可审计。没有引入 coverage.py / JaCoCo，也没有把“覆盖率必须提升”作为唯一门禁——那会诱发浅层测试，且和第 19 节「本地、确定性、零新增重依赖」的定位冲突。
4. **AI 相关验证继续留在本地可选**。模板参数、质量体检、失败留痕都是确定性的，能进 CI；真实模型调用仍由用户在本机点按钮触发，CI 只跑假 API / 静态解析。qodo-cover 已停维且为 AGPL，只借思路不借代码。

**验证**：全量 1088 passed（本轮新增 16 条回归锁：噪声路径归一化/通配与条数上限、产物哨兵、CLI flag、模板参数冲突与跨调用隔离、质量评分、失败留痕、覆盖维度多选框无默认值警告，以及文档一致性、News 版本、深度文档、安全策略与工具内嵌说明锁）。E2E 另补 8 条浏览器用例，覆盖噪声字段正反向、产物落地、配置过期、模板参数护栏、失败留痕与空态。回归锁在 `tests/test_benchmark_keploy_gotests_qodo.py`、`tests/test_docs_consistency.py` 与 `tests/test_tool_docs_consistency.py`。

## 42. 对标 DevPulse / coverity_metrics / MantisBT：只取结果指标、离线交付与配置纪律

**决策**：本轮落地三项——缺陷绩效结果型健康分（0–100 + 四档分层 + 基线偏移护栏）、报告链离线可携带化（ZIP 反向渲染 + 匿名化稳定映射 + 大表格上限）、分层配置（内置默认 + 用户覆盖 + 写入前备份）。明确不做 DORA 数据采集器、不做 Coverity 集成与 Plotly 图表、不做 PHP/数据库缺陷平台、不引入任何 npm 依赖、不把匿名化设为默认行为。

**为什么**：三个仓库的共同点是「把可信度做成机制」而不是「功能多」。DevPulse 拒绝活动量指标，只留 5 个结果型 KPI 并合成健康分与分层；coverity_metrics 把产物做成离线可携带 ZIP，支持反向渲染、匿名化交付与跨期趋势；MantisBT 用 config_defaults / config_inc 两层配置让升级不覆盖用户改动。QA Toolkit 的缺陷绩效页此前只有超时率表格，读者答不出「这轮好不好、比上轮差在哪」；报告 zip 只能解包看 JSON；配置多为进程内覆盖、没有落盘用户层。这三点都能增量补，不需要新运行时。

**实现方式与取舍**：

1. **健康分只算结果型 KPI，不做趋势臆测**。新增 `core/metric_health.py`，从绩效汇总行与超时明细构造四个 KPI（超时响应率、一级超时占比、受影响人员占比、平均超时倍率），各有 Elite/Alert 阈值，归一到 0–100 加权成综合分，再按 Elite/Strong/Moderate/Alert 四档分层。偏移检测要求「本次 + 基线」两份快照，只有一份时不判断，和第 33 节 `run_history` 的 `len(trend)<2` 护栏同源。没有引入 DevPulse 的 Cycle Time / MTTR / 架构漂移采集——那需要接 GitHub / Jira / PagerDuty，与「单机、零常驻服务」冲突。
2. **报告 zip 可反向回灌，匿名化默认关闭**。新增 CLI `report-from-zip`，从归档 zip 在内存里读 `results.json` 与 trace 重建单文件 HTML（体积/数量护栏防解压炸弹），不需要当初的结果目录。`bundle-report --anonymize` 把用例名/ID 换成稳定 `case_NNN`，mapping 写在 zip 外、权限 600；原始附件不进匿名包（附件 JSON 含真实用例名会绕过脱敏）。匿名化函数幂等——CLI 先匿名 results、再连同 trace 匿名一次，二次映射会产生 `case_002 → case_004` 的假别名（回归锁已做负向验证）。
3. **大表格上限在前端，筛选仍覆盖全部**。查看器用例列表默认铺前 50 条，超出时给「展开全部」按钮；筛选状态作用于全部用例，避免「搜到第 60 条却看不到」。和 coverity_metrics 的 `--table-row-cap` 同源，但数据在内联 HTML 里，所以上限写进 TS 并随构建产物提交，使用者零安装。
4. **配置分层走原子写 + 备份**。新增 `config/settings.py`，内置默认随代码升级、用户 JSON 单独放 `workspace/settings.json`，深合并只接受已知键、未知键告警；写入用临时文件 + `os.replace`，已有文件先备份成带时间戳的 `.bak`，权限收紧到 600。对应 MantisBT 的升级前备份纪律，但不引入数据库与 web 安装流程。

**验证**：全量 1088 passed（本轮新增 22 条回归锁：KPI 归一/分层边界、偏移护栏、空集与除零、ZIP 回灌正反与体积护栏、CLI 反向渲染、匿名化幂等与 mapping 不出包、默认不匿名、表格上限、配置深合并/损坏回退/备份/CLI，以及四语 tool_docs 健康分说明锁）。E2E 另补 6 条浏览器/CLI 用例，覆盖缺陷绩效健康分空态、报告往返与损坏护栏、匿名化映射、分层配置。回归锁在 `tests/test_benchmark_devpulse_coverity_mantis.py`、`tests/test_docs_consistency.py` 与 `tests/test_tool_docs_consistency.py`。

## 43. 三项内核整理：运行时外置、跨页状态收敛、可取消执行句柄

**决策**：本轮落地三项纯工程整理，均不改变对外行为——生成脚本运行时源码外置为真实模块（#583）、跨页 `session_state` 用 typed store 门面收敛（#584）、子进程执行封装为可取消/流式句柄（#585）。

**为什么与取舍**：

1. **运行时源码外置**。原先 `api_test_core.py` 用巨型字符串常量内嵌约 880 行生成脚本、`script_sandbox.py` 内嵌约 605 行运行时源码，既难做静态检查也让主文件膨胀。抽成 `core/generated_script_runtime.py` 的 `RUNTIME_SCRIPT_TEMPLATE` 与 `core/sandbox_runtime_source.py` 的 `RUNTIME_SOURCE`，主文件相应瘦身；保留字节级兼容与函数签名不变，避免生成物语义漂移。iframe 的 `document.lang` 同步改用裸 JS 常量拼接，杜绝嵌套 `<script>`。
2. **跨页状态收敛**。新增 `ui/state/app_state.py`，以 `AppState` + `SHARED_STATE_KEYS` + `init_shared_state()` 收敛 6 个跨页 key（`selected_tool` / `recent_tools` / `locale` / `tool_picker_compact` / `hero_expanded` / `scroll_to_tool_workspace`），在入口统一初始化并做默认值/去重/一次性 scroll flag 处理。旧读写点保留门面，行为不变；诊断视图用 `@st.fragment` 局部刷新。
3. **可取消流式句柄**。新增 `core/run_handle.py`，以 `Popen` 逐行读 + `cancel()`（terminate → kill → wait）+ 全局/空闲两级超时 + 有界缓冲封装子进程执行；`api_test_core` 增加 `start_run()` / `finish_run()` 复用既有 `CASE_RESULT` 解析器，旧 `_run_command` 不动。取消/超时场景保留已完成的部分结果并标注状态。

**验证**：全量 1108 passed（本轮新增 20 条回归锁：`tests/test_generated_script_runtime.py` 5 条锁外置结构与字节兼容、`tests/test_app_state.py` 6 条锁默认值/幂等/去重/一次性 scroll flag、`tests/test_run_handle.py` 9 条锁流式/取消保留部分结果/超时/有界缓冲/坏行隔离/无僵尸进程）。

## 44. 对标 lnav / Graylog / Loki：只取单机可落地的日志分析表达，不取采集与查询引擎

**决策**：本轮落地六项——格式自动识别（JSONL / CSV / Syslog / Web 访问日志 / 键值对 / 纯文本）、gzip/zip 自动解压导入、按可配置分桶的级别堆叠直方图、低基数字段分面、条件预设保存复用、错误/慢日志/错误占比阈值告警。明确不做 SQL 控制台、不做实时 tail、不做采集 pipeline、不做 LogQL 与对象存储。

**为什么**：lnav 强在「一眼认出格式 + 按时间看分布」，Graylog 强在「保存查询 + 告警」，Loki 强在「标签索引」。三者共同的前提是日志已经进了各自的引擎，而 QA Toolkit 的用户手上往往只有一份测试过程导出的日志文件，最痛的是「几万行里先看什么」。格式识别、直方图和分面不需要新服务就能补上；采集与查询引擎是另一类产品，硬搬会把单机工具变成半套平台。

**实现方式与取舍**：

1. **格式识别与解压都是纯标准库**。新增 `detect_log_format()` 与 `decompress_log_bytes()`，按魔数/扩展名处理 gzip/zip，zip 优先挑日志类扩展名、再挑最大成员，避免误选 README。解压后的字节沿用原有 UTF-8/GBK 回退链；新增 CodeQL 回归锁约束键值对正则用有界量词，防止长串无等号输入触发多项式回溯。**当前没有解压体积上限**，超大压缩包会占内存，导入前需确认来源与大小——这一点如实写进安全文档，不假装已有护栏。
2. **直方图与分面跟随当前过滤范围**。级别直方图和标签分面都基于「当前生效的过滤结果」而不是原始全量，否则图表和表格对不上。`key=value` 与 `[组件]` 提取出的 duration/time 等高基数字段被排除，避免分面表被唯一值淹没。
3. **预设与告警走声明式状态**。条件预设保存在 `session_state`，可保存/应用/删除；阈值填 0 即关闭。没有引入规则 DSL 或后台调度器——告警只在当前分析结果的概览页提示，属于「看得见」而不是「推送得出去」。

**验证**：全量 1137 passed（日志核心 16 条、页面与文档回归 34 条）；专项 E2E 6/6，覆盖格式识别、标签分面、条件预设与阈值告警。文档同步四语工具内说明与注意事项、MANUAL、README 中英、SCREENSHOTS 中英；清掉「自动应用过滤 / streaming-limited」这类实际不存在的开关描述。

## 45. 对标 Superset / Metabase / Redash：把仪表盘表达搬进单数据集工作台，不做 BI 平台

**决策**：本轮落地五项——全局过滤联动、语义层计算指标、图表预设与多卡片仪表盘、字段 X-Ray、指标阈值告警。明确不做 SQL Lab、不做数据源管理、不做模型/问题库、不做订阅报表与多租户。

**为什么**：三个平台的共同点是「把探索过程沉淀成可复用的表达」：Superset 的语义层与仪表盘筛选器、Metabase 的 X-Ray、Redash 的告警。QA Toolkit 的 BI 页已经有质量诊断、透视与单图画布，缺的是「改一次条件，所有图一起变」和「把这次的配置留下」。这些都能在已导入的 DataFrame 上做，不需要元数据数据库或查询调度。

**实现方式与取舍**：

1. **过滤只算一次，所有图表共用**。全局过滤是多条件 AND，保留每一步命中数，图表工作台、X-Ray 与仪表盘都读同一份过滤结果；不会出现在 A 图筛了、B 图没筛的错位。
2. **计算指标走 AST 白名单**。新增 `parse_metric_expression()` / `evaluate_metric_expression()`，递归放行字段名、数字与 `+ - * / ()`，拒绝函数调用、属性访问、下标、布尔与条件表达式；除零记为 NaN，不让一条脏数据毁掉整张图。与第 16、40 节同一条安全线：不用 `eval`，不引新运行时。
3. **预设与仪表盘是配置，不是新文件格式**。保存的是图表类型、轴、聚合方式等键，多个预设一键铺成多卡片；修复了「生成仪表盘」点击后缺一次 rerun 导致卡片不刷新的交互缺陷。X-Ray 按字段类型与基数给出画像与图表建议，不做 Metabase 的模型语义层。
4. **告警是页内提示**。指标上下限阈值填 0 关闭，不做定时检查与邮件推送——单机工具没有常驻服务，承诺推送等于承诺一个新的运维面。

**验证**：全量 1137 passed（BI 核心 14 条、页面 22 条）；专项 E2E 7/7，覆盖过滤联动 4→2 行、危险表达式被拒、预设与仪表盘、字段 X-Ray。文档同步四语工具内说明、MANUAL、README 中英、SCREENSHOTS 中英，清掉「六个分析标签」这种实际为 7 个主标签的过时表述。与第 44 节共用同一套文档回归锁：README 对标表/怎么选/能力表/路线图、DESIGN 章节、演示与贡献/安全文档缺一项即 CI 失败。

## 46. 对标 delta / difftastic / WinMerge：借表达与边界，不借终端 TUI 与 AST 引擎

**决策**：本轮落地三组能力——delta 的差异组导航、并排行号/上下文与行内词级高亮；difftastic 的「结构比、解析失败回退」思路（本版只做 JSON）；WinMerge 的 ZIP 文件清单对比与受控忽略项。明确不做 Git pager / TUI 键盘操作、不做 tree-sitter 全语言 AST diff、不做 AST 合并或结构补丁、不做目录树浏览与合并编辑、不做用户自定义正则忽略行。

**为什么**：三者都解决「差异太多看不过来」，但各自的前提不同。delta 是终端里读 Git diff 的查看器，靠语法主题、并排、行号和 n/N 跳转提高效率；difftastic 用语法树看重构后的真实变化，代价是性能和对解析器的依赖；WinMerge 强在文件夹级逐文件核对与合并。QA Toolkit 的文本对比工具已经有行级/词级表和统一 diff，缺的是「先缩小范围，再看细节」的导航，以及「JSON 只是键顺序变了」「两个目录差了哪些文件」这两类高频问题。与其引入浏览器引擎或 tree-sitter，不如把这三件事做成受控的纯 Python 能力。

**实现方式与取舍**：

1. **导航与高亮只改表达，不改匹配内核**。`build_side_by_side_rows()` 复用现有 `get_matcher()` 的 opcodes，给每组差异编号并映射回源文件行号；页面用「跳转到差异组 + 上一组/下一组」替代 delta 的 n/N 按键，避免把 TUI 交互搬进 Streamlit。行内词级高亮复用 `compare_token_texts()` 的分段，在并排 HTML 里给删除/插入加样式；所有动态文本先 `html.escape`，不因为加了高亮就打开 XSS 口子。并排视图硬上限 500 行，超出截断并给出导出提示。
2. **JSON 结构对比明确退化路径**。`compare_json_structures()` 只解析 JSON，按路径输出新增/删除/修改/类型变化；对象键排序后比较，数组顺序敏感。解析失败、单侧超过 20 万字符、节点超过 5000 或层级超过 20 时直接返回 `available=False` 和原因，UI 显示「已回退到行级/词级对比」，绝不把「没解析出来」说成「两侧等价」。本版不引入 tree-sitter：多语言 AST 需要 vendored parser 和持续跟随语法版本，与「零新增重依赖、本地确定性」冲突；AST 合并和结构补丁同理明确不做。
3. **ZIP 文件对比把安全边界前置**。`read_zip_texts()` 在读取前就检查条目数（100）、单文件体积（200 KB）和总解压体积（2 MB），跳过绝对路径、`..`、盘符、符号链接、加密条目；glob 过滤模式限制 200 字符，避免用户模式本身变成新的攻击面。只比较文本文件清单与逐文件行数变化，使用默认行级规则，不套用侧栏忽略选项——把「文件对比」和「文本对比」的口径分开写进工具内说明，避免读者误以为忽略大小写也会作用到 ZIP。
4. **忽略规则保持固定白名单**。WinMerge 支持正则忽略行，但用户提供的正则在长文本上可能触发 ReDoS；本版不开放该能力，继续用「忽略大小写 / 空白 / 空行 / 标点 / 全部空白」固定规则。语法高亮是纯展示选项（自动/JSON/Python/JavaScript/SQL），不参与差异判定。

**验证**：全量 1173 passed（本轮新增 16 条：`tests/test_text_comparison_parity.py` 覆盖结构等价/类型变化/数组顺序/解析回退/行数截断、并排上下文与分组过滤、HTML 转义、ZIP 安全上限与 glob 过滤、AppTest 六标签装配）。专项 E2E 新增 1 个文件，覆盖差异组导航、行内高亮、JSON 结构差异与 ZIP 文件对比；文档同步四语工具内说明、MANUAL、README 中英、DESIGN、SCREENSHOTS 中英与贡献/安全文档。跨章节回归锁继续沿用第 45 节那套，并新增本节的 needle。

## 47. 对标 Text-Statistics / text-count：取可读性与发布前检查，不取词表与平台精算

**决策**：本轮落地四项能力——Text-Statistics 的英文可读性评分（Flesch Reading Ease / Flesch-Kincaid Grade / Gunning Fog）与音节规则估算；text-count 的平假名/片假名分列、朗读/常规/快速三档时长、六个社交渠道字数检查。明确不做 Dale-Chall / Spache 词表依赖、不做单复数转换、不做主题切换、不做平台按字节权重的精算。

**为什么**：前几轮对标解决的是「数据怎么算」，这两个项目解决的是「这段文字能不能发出去、读起来费不费劲」。QA Toolkit 的字数统计已有字符分类、词频、重复行和阅读时间，但缺两类高频判断：英文文档的可读性是否过载，以及文案是否超出目标平台字数。这两件事都能在已有扫描结果上算出来，不需要词表下载或平台 API。

**实现方式与取舍**：

1. **可读性公式只在英文足够时启用**。`readability_scores()` 复用现有 `latin_words` 与 `sentences`，按 Text-Statistics 的原始系数计算三项评分并收进各自区间；英文词不足 2 个或没有句子就返回 `available=False` 和原因。中文/日文不会被硬塞进英文公式——那会把「每个汉字算一个词」的口径变成误导性年级数。
2. **音节是规则估算，边界写进界面**。只保留 ASCII `a-z`、数连续元音组、去词尾静音 e（`-le` 除外），带重音字母按基字母处理，`café` 计 1 个音节；超长 token 截断到 64 字符。同音异义词无法按上下文区分，界面与工具内说明都直接写明，不把估算包装成精确值。
3. **假名分类走既有注册表**。在 `text_analysis_registry` 注册 `hiragana`（U+3041–U+309F）和 `katakana`（U+30A0–U+30FF），沿用「分类数之和等于总字符数」的口径；中文/日文汉字共用 `cjk_chars`，不假装 Unicode 能区分汉字来源。E2E 抓到过一处真实缺陷：假名在 Unicode 分词器里被误当拉丁词，日文文本因此拿到了英文年级评分；现在 `_is_non_latin_script()` 统一排除汉字、假名、韩文与 emoji，假名改按阅读单元逐个计入。
4. **三档时长与渠道检查都是本地口径**。朗读 150、常规取用户设置（默认 220）、快速 400，同一份 `reading_units` 算三遍；渠道上限按 text-count 的 280 / 160 / 150 / 2200 / 3000 / 63206 实现，只给「当前 / 上限 / 剩余 / 是否超限」。X 与 SMS 对 CJK 实际按更重权重计费，界面明确写「未超限不等于平台一定接受」，避免工具替平台承诺。

**验证**：全量 1173 passed（本轮新增 14 条：`tests/test_text_readability.py` 覆盖音节规则、三项评分与 clamp、中文回退、三档时长、六个渠道上限、日文假名分列、导出段落与异常文本不抛错）。专项 E2E 新增 1 个文件，覆盖可读性评分、假名分列与渠道检查；文档同步四语工具内说明、MANUAL、README 中英、DESIGN、SCREENSHOTS 中英与贡献/安全文档。跨章节回归锁沿用第 46 节那套，并加入本节 needle。

## 48. 对标 RegExr / grex / regex-tester-with-explainer：借解释与速查，不借双引擎与 DFA 最小化

**决策**：本轮落地三项能力——regex-tester-with-explainer 的 token-by-token 大白话解释（正则测试页新增「表达式详解」标签）；RegExr 的悬停看详情与 Reference 语法速查（彩色片段 `title` 悬停 + 速查折叠区）；grex 的重复子串量化（`ababab` → `(?:ab){3}`，接入示例反推）。明确不做 JavaScript/PHP 双引擎切换、不做社区模式库与评分、不做 DFA 状态最小化与全量字符类转换、不做浏览器明暗主题与正则生成。

**为什么**：三个项目各自解决了正则工具的一个高频痛点，但前提不同。RegExr 强在边写边学，靠悬停详情和内置 Reference 降低记忆负担；grex 用 DFA 最小化从样例反推最短正则，代价是结果仍常需手工优化；regex-tester-with-explainer 把重点放在「读懂别人写的正则」——逐段编号解释，单文件离线。QA Toolkit 的正则测试已有匹配明细、分组、替换 Diff、收藏、代码生成、示例反推和风险提示，唯独缺「这段表达式到底在说什么」。三者的精华都能在已有纯 Python 栈上落地，不需要引入浏览器引擎或 Rust 库。

**实现方式与取舍**：

1. **详解是纯字符串扫描，不编译表达式**。`explain_regex_pattern()` 手写 tokenizer，把锚点、字符类、量词（含惰性）、分组、环视、分支、通配符、转义、反向引用、内联开关逐段拆开，每段给中文说明与提示。关键取舍：不调用 `re.compile`，因此非法/不完整表达式（`[abc`、孤立反斜杠）也能解释且不抛异常，UI 明确写「能解释不等于能编译通过」。这让「读别人贴来的残缺正则」成为可用场景，同时避免把解析建立在引擎错误之上。
2. **悬停详情用 `title` 属性，速查走折叠区**。借鉴 RegExr 的「roll over for details」，每个 token 渲染成按类别着色的 `<code title="...">`，说明先经 `html.escape` 再进 `unsafe_allow_html`；表格逐段列出类别/说明/提示，语法速查与引擎差异分别折叠。类别着色只依赖本地映射表，不引入前端依赖；所有动态文本转义，不因加详解打开 XSS 口子。
3. **引擎差异写进界面，不假装通用**。详解以 Python `re` / PCRE 为主，页内「引擎差异」折叠区直接列出 JS `(?<name>...)` 与 Python `(?P<name>...)`、Go 不支持后顾、反斜杠在代码字符串需双写等差异；工具内说明再强调一遍「执行仍以当前引擎为准」。这是 regex-tester-with-explainer 诚实边界的延续——解释归解释，执行归执行。
4. **示例反推只借重复量化，不搬 DFA**。`_build_repetition_pattern()` 找能完整覆盖输入的最短重复单元且长度至少 4，`ababab` → `(?:ab){3}`，接进 `generate_regex_from_examples()` 的单值分支，失败则退回字面量转义。多示例仍以既有字符类泛化为主，避免改变已锁的输出。DFA 最小化和 `\d/\w` 全量转换会放大「生成结果匹配范围超出样例」的风险（grex 自己也强调要人工复核），与「本地确定性、生成即可复核」冲突，明确不做。

**验证**：全量 1184 passed（本轮新增 6 条：`tests/test_regex_tools.py` 的 5 条锁逐 token 类别/惰性量词/环视与内联开关/非法输入健壮性/速查结构/重复子串量化，`tests/test_regex_tester_page.py` 的 2 条 AppTest 锁详解 tab 的输入→解析→带回测试页→运行全链路与空输入无异常）。浏览器级 E2E 另验：12 个悬停徽标、`title` 中文详情、逐段表格、语法速查与引擎差异折叠区、交互按钮均正常，无 JS 异常。文档同步四语工具内说明（新增第五模块与详解边界）、MANUAL、README 中英（对照表 31→34、顶层 11→14、能力表与路线图）、DESIGN、SCREENSHOTS 中英与贡献/安全文档。跨章节回归锁沿用第 47 节那套，并加入本节 needle。

## 49. 对标 CyberChef / Ciphey / VeraCrypt：借自动拆解与认证因子，不借执行器与容器格式

**决策**：本轮落地三组能力——CyberChef 的 Auto Bake、操作搜索、配方分步与中间结果；Ciphey 的多层自动解码链、明文启发式评分与线索约束；VeraCrypt 的密钥文件认证因子与 PIM 换算迭代次数。明确不做断点调试、URL 配方分享、2GB 文件、Brainfuck 等程序执行、hash 爆破、隐藏卷，也不生成或读取 VeraCrypt 容器。

**为什么**：前面几轮对标解决的是「数据怎么查、文本怎么比」，这轮解决的是「一段来路不明的编码怎么拆」和「KDF 参数怎么设得更像真实系统」。CyberChef 强在人能显式编排每一步，Ciphey 强在不知道编码类型时也能搜索链路，VeraCrypt 强在把口令之外的认证因子和迭代成本显式化。三者共同点是本地计算，正好贴合 QA Toolkit 的数据不出本机边界。

**实现方式与取舍**：

1. **自动解码是有界搜索，不是猜谜执行器**。`auto_decode()` 用广度优先搜索八种可逆操作，深度最多 5、候选 12、尝试 96、时间预算 2 秒、输入 20,000 字符；每一步结果去重，先达到 70 分阈值就返回。明文判定按可打印比例、中文/英文特征、JSON/IP/邮箱/URL/CTF 标志和 Base64 残留打分，界面始终标注「仅为候选，请人工复核」。Ciphey 的 A* 与并行解码在浏览器单会话里收益有限，换成有界 BFS 更可预测、更容易 E2E。
2. **线索子串替代正则 crib**。Ciphey 用 `-r` 正则约束明文，但 Streamlit 输入来自用户、长度不可控，正则在 20,000 字符上可能触发 ReDoS。这里只做简单子串匹配（`crib in text`），并在说明里写明「不是正则」；效果少一点，换来无灾难性回溯。
3. **配方保留中间结果，但不分享输入**。`run_recipe()` 顺序执行最多 6 步，输出的 `DecodeStep` 同时记录操作名、输入输出长度和中间文本；`serialize_recipe()` 只导出操作名 JSON，不含输入数据，避免把密钥或密文写进可分享链接。CyberChef 的断点与 URL hash 深度链接都不做——单页 Streamlit 上会引入会话复杂度和信息泄露风险。
4. **Auto Bake 只覆盖低风险操作**。勾选后编码/解码与摘要/HMAC 在输入变化时自动重算，PBKDF2、对称加密和 RSA 仍需点按钮；后者涉及高迭代或密钥生成，自动运行会让 rerun 变成性能陷阱。结果签名沿用现有 `build_crypto_signature()`，输入一变就显示「结果已过期」，避免误读旧结果。
5. **密钥文件与 PIM 是派生参数演练，不是容器兼容**。口令和最多 3 个密钥文件用长度前缀拼接，避免「ab|c」与「a|bc」撞车；再用 PBKDF2-HMAC-SHA256（10 万次）压成派生材料。CodeQL 首轮把「口令直接进 SHA-256」判成高风险快哈希，改成 PBKDF2 后消除；IPv4/URL/CTF 标志/邮箱识别也从正则改成纯字符串扫描，顺手消掉四条回溯告警。PIM 按 `15000 + PIM × 1000` 换算迭代次数，并强制提示「PIM 忘了等同于密码丢失」。界面和四语说明都写明不兼容 VeraCrypt、不生成/读取容器、不提供隐藏卷——隐藏卷还涉及多快照攻击等不在本项目安全模型内的能力。
6. **操作搜索是注册表过滤**。编码操作原本由 `get_encoders()` 注册，新增搜索框只在名称与描述里筛选，不改变注册顺序和现有 key；E2E 用「JWT」筛出 `Base64 (URL-safe)`，验证扩展点没有被 UI 改坏。

**验证**：全量 1220 passed。新增 `tests/test_crypto_workbench.py` 12 条单测覆盖多层解码链、明文评分、线索约束、输入上限、配方中间结果、JSON 往返、PIM 公式、密钥文件长度前缀与 KDF 稳定性；另有 5 条 AppTest 页面锁覆盖智能解码、配方、搜索、Auto Bake 与 PIM 切换。浏览器级 E2E 另写 `28-crypto-benchmark.e2e.ts`，覆盖自动解码链、配方中间结果、Auto Bake 无点击刷新、PIM 公式与输入上限报错。文档同步四语工具内说明、MANUAL、README 中英（对照表 34→37、顶层回到 5 项、能力表与路线图）、DESIGN、SCREENSHOTS 中英与贡献/安全文档。跨章节回归锁沿用第 48 节那套，并加入本节 needle。

## 50. 对标 json_repair / json-formatter / JSONify：把修复、可读性与比较表达搬进本地 JSON 页

**决策**：本轮落地三项能力——json_repair 的「严格解析优先、失败才启发式修复并逐条记录动作」（解析页新增「容错修复」按钮）；json-formatter 的结构统计、树形视图与子串搜索（解析结果区）；JSONify 的对比选项、差异分桶筛选与 JSONPath 实时查询（对比页与查询页）。明确不引入 `json-repair` 依赖、不做 schema 引导修复、不做 URL 加载与浏览器快捷键、不做原生桌面壳与历史记录。

**为什么**：三个项目覆盖 JSON 处理的三个不同痛点。json_repair 面向 LLM 输出里的坏 JSON，强在「先走标准库快路径，再按启发式补全」；json-formatter 解决的是「大 JSON 怎么看」，靠树视图、搜索和统计降低阅读成本；JSONify 把格式化、对比、JSONPath 放在一个 macOS 原生窗口里，比较选项和实时查询最值得借鉴。QA Toolkit 的 JSON 页已有解析、JSONL、JSONPath 与结构对比，缺的是坏输入兜底、结果可读性和「按业务口径比较」。三者都能在现有纯 Python + Streamlit 栈上落地，不需要新运行时。

**实现方式与取舍**：

1. **修复是纯字符扫描，不执行输入**。`json_repair.py` 依次做：剥离前后描述文字、去注释、单引号转双引号、给裸键补引号、Python 字面量归一、去尾逗号、补/修括号。每步只在原文变化时记录动作，`utf-8` 与 `json.dumps` 负责转义；修复完仍要过一次标准库解析。输入 20 万字符、12 步、1000 处编辑上限，防止大输入把页面卡死。与 json_repair 不同，不做 schema 引导修复也不承诺语义等价——结果页始终提示人工复核。
2. **严格快路径优先**。合法 JSON 直接 `parse_json_text(strict=True)` 返回，不经过任何启发式变换，避免把本来正确的 `"a": 1` 改成 `"\"a\"": 1`。这是 json_repair README 里反复强调的 antipattern 规避：先严格解析，失败才 repair。
3. **统计与搜索复用已有结构分析**。`analyze_json_structure_safe` 已有 200 层 / 2 万节点上限，本轮把节点数、键数、数组数、最大深度和 UTF-8 字节数直接展示；搜索按键名与标量文本做子串匹配，迭代遍历并限制 100 条命中 / 2 万节点。没有引入正则搜索，避免把用户查询变成 ReDoS 入口。
4. **对比选项用规范化键做多重集匹配**。`ignore_array_order` 先把元素规范成带类型前缀的字符串，再用桶匹配，避免 O(n²) 两两比较；`structure_only` 把标量统一成 `scalar`，只比较对象/数组/标量的形状。字符串归一化只做 `strip` 与 `casefold`，不做 locale 排序或语言相关折叠。差异分桶按「仅 JSON1 有 / 仅 JSON2 有 / 值类型差异」统计，筛选只改展示，不改变已有差异报告口径。
5. **实时查询是显式勾选，不是默认行为**。Streamlit 每次控件变化都会 rerun，默认实时会在 2M 字符输入上反复解析。JSONPath 的实时查询默认关闭，勾选后按输入签名判断是否需要重跑；解析页的实时语法校验同样只在 20 万字符以内执行。文件上传只接受本地 UTF-8 且 ≤ 20 万字符，明确不做 URL 加载以守住「数据不出本机」。

**验证**：全量 1220 passed（本轮新增 12 条：`tests/test_json_parity.py` 的 10 条与 `tests/test_tool_docs_consistency.py` 的 2 条四语文档锁 覆盖严格快路径、注释/单引号/尾逗号/截断括号修复、超限与不可修复拒绝、对比选项、结构模式、搜索上限与 3 条 AppTest 页面锁）。浏览器级 E2E 新增 `29-json-parity.e2e.ts`，覆盖容错修复、对比选项与差异筛选、实时查询。文档同步中英 README（对照表 37→40、短表回到 5 项、怎么选、能力表、路线图、测试数与 E2E 文件数）、MANUAL、SECURITY、SCREENSHOTS、CONTRIBUTING 与四语工具内说明。

## 51. 对标 dayjs / Joda-Time / date-fns：把时间语义层搬进时间处理工具

**决策**：本轮只借鉴三个库最有辨识度的「语义层」能力，落地六个功能：相对时间 humanize（dayjs `relativeTime` / date-fns `formatDistance`）、日历期与精确时长分离（Joda-Time `Period` vs `Duration`）、严格格式解析（dayjs `customParseFormat`）、区间判断与枚举（date-fns `isWithinInterval` / `eachDayOfInterval` / `differenceInCalendar*`）、ISO 周历（Joda-Time ISO8601 / dayjs `weekOfYear`）、dayjs 风格高级格式 token（`advancedFormat`）。实现集中在新的 `utils/datetime_parity.py`，`DateTimeUtils` 只加薄封装保持向后兼容；UI 作为「高级能力 → 语义时间」子标签接入，不改任何既有计算逻辑。

**为什么**：qa-toolkit 的时间工具已经能「算得对」——时间戳、工作日、SLA、Cron、时区换算都有，专项审计也修过 19 项问题。差距不在计算，而在「怎么表达」：算出 65 天差，用户想要的是「约 2 个月后」；算出 1 个月，得说清它不等于 30 天；区间统计要说明边界是否包含；跨年周要按 ISO 周历年归属。这三个库恰好各解决一类表达问题，且都能用标准库 + 已有 pytz 在零新依赖下实现。不引入 dayjs / date-fns 的 npm 包（会增加 Node 运行时与浏览器分发），也不搬 Joda-Time 的多日历系统（ISO8601 已是默认，农历/佛历等超出测试联调场景）。

**实现方式与取舍**：

1. **相对时间按 date-fns 阈值分档，近似单位显式标注**。45 秒内说「刚刚」，之后按分钟/小时/天/月/年就近取整；月/年按 30/365 天近似，中文结果带「约」、英文带 `about`。带时区的目标时间用同一时区取基准时刻，避免「本地时钟 vs 目标时区」的静默错位；naive 与 aware 混算直接报中文错误。
2. **Period 与 Duration 分开是 Joda-Time 的核心设计**。日历期用逐段推进算年/月/日/时/分/秒，月偏移按目标月最后一天钳制（1 月 31 日加 1 个月落在 2 月 28/29 日）；精确秒数单独用 `total_seconds()` 给出，ISO-8601 串只描述日历期。这样「1 个月 ≠ 30 天」不需要在文案里反复解释。
3. **严格解析用 strftime 往返校验**。普通 `strptime('%Y-%m-%d')` 会吃下 `2026-4-6`，与 dayjs customParseFormat 严格模式的预期不符；这里要求 `parsed.strftime(fmt) == 原文本`，非补零写法直接拒绝并给出可操作错误。宽松解析仍由原有「时间戳转换」页负责，两条路径互不干扰。
4. **区间默认左闭右开 [start, end)**。这与 date-fns / Joda-Time Interval 的约定一致，`[9:00,12:00)` 与 `[12:00,18:00)` 不会重复计算 12 点。枚举含首尾但单次上限 100 天——Streamlit 渲染上千行表格会拖垮页面，上限错误明确提示缩小范围或加大步长。
5. **ISO 周历解决跨年周归属**。`2024-12-30` 的日历年份是 2024，但 ISO 周历年是 2025、属于 `2025-W01`；按周做统计时两种口径混用会算错一圈。页面直接展示 ISO 周历年、周序号、周一/周日与跨年标记。
6. **高级格式 token 用逐字符扫描，不编译用户正则**。`format_advanced` 支持 `YYYY MM DD HH mm ss SSS Q Do X x W WW GGGG dddd` 等 token，方括号字面量输出；按 token 长度降序匹配避免 `DD` 被 `D` 抢先。用户模式串最长 200 字符，全程字符串比较，不存在 ReDoS 面。界面与四语说明都写明「逐字符扫描、不接受用户正则」。

**验证**：全量 1256 passed（本轮新增 32 条 `tests/test_datetime_parity.py` 单测，覆盖相对时间中英/阈值/时区混用、Period 字段与月末钳制、严格解析拒绝非补零、区间边界与上限、跨年周、token 优先级与长度上限，外加 AppTest 页面锁）。浏览器级 E2E 新增 `30-time-semantics.e2e.ts`，6 条覆盖相对时间、日历期分解、严格解析成功与拒绝、区间语义、ISO 周历与高级格式。文档同步中英 README（对照表 40→43、短表、怎么选、能力表、工具表、路线图、测试数与 E2E 文件数）、MANUAL、中英演示文档的「6.1 时间处理」小节、SECURITY、CONTRIBUTING、四语工具内说明与 DESIGN 本节。后续全局检查补齐了能力表、工具表与演示文档三处遗漏，并加回归锁钉住。


## 52. 对标 Upscayl / ImageMagick / Squoosh：图片工具补语义层

**决策**：本轮只借鉴三个项目最有辨识度的语义能力，落地到图片工具新增的「图片体检」标签页：属性报告（ImageMagick `identify`）、差异对比（`compare -metric` + Squoosh 并排对比）、质量阶梯（Squoosh 质量/体积权衡）、放大增强（Upscayl 前后对比 + 诚实能力边界）。实现集中在新的 `utils/image_parity.py`，不调用外部命令、不引入新依赖（纯 Pillow + 标准库），已有八个 tab 的逻辑一行不改。

**为什么**：图片工具已经能「做出来」——格式转换、目标体积、批量造图、尺寸/翻转/旋转/裁剪/水印都有，专项审计也修过一批问题。差距在「说清楚」：测试产出的图片究竟多大尺寸、什么模式、有没有 EXIF；两张截图差了多少像素、差在哪；压缩到 100KB 到底损失多少质量。这三个项目恰好各解决一类表达问题，且都能用标准库 + 已有 Pillow 实现。明确不做：Upscayl 的 GPU/AI 模型（引入 Vulkan 与模型分发）、ImageMagick 的外部命令与全格式矩阵（安全策略与部署复杂度）、Squoosh 的 WASM 编解码器（浏览器引擎与 Node 运行时）。

**实现方式与取舍**：

1. **属性报告走采样，避免超大图卡顿**。像素统计先把图缩到 100 万像素以内再交给 Pillow 的 `ImageStat`，报告标明是否采样；EXIF 只挑排查常用的 12 个字段，明确提示导出默认不保留（可能含定位信息）。
2. **差异对比不静默缩放**。尺寸不同直接报错——截图回归里尺寸不一致本身就是首要缺陷，自动对齐会掩盖问题；差异像素统计用 `ImageChops.lighter` 合并通道取最大差值再走直方图（C 实现），不做 Python 逐像素循环。PSNR 用 `ImageStat.rms` 求 MSE，完全相同返回 `None` 而不是无穷大，避免展示层误导。
3. **质量阶梯复用既有导出口径**。直接调 `ImageProcessor.save_image_to_bytes`，保证阶梯里的体积与正式导出完全一致；只对有损格式开放，最多 10 档。
4. **放大增强诚实标注边界**。插值放大 + 可选 USM 锐化，上限 8 倍并复用注册表输出尺寸预算；页面与四语说明都写明「不生成真实细节、不能替代 AI 超分、无法修复失焦」。
5. **顺带修复一个既有缺陷**：`configure_image_limits` 原先直接改 frozen dataclass 实例的 `__dict__`，任何持有 `get_image_limits()` 返回值的调用方会被静默污染（新增的放大上限测试暴露了它）；改为先拷贝再更新，并加负向验证。

**验证**：全量 1274 passed（本轮新增 16 条 `tests/test_image_parity.py` 单测，覆盖属性/采样、差异定位与 PSNR、尺寸不一致拒绝、质量阶梯上限、放大边界与输出预算，外加 AppTest 页面锁）。浏览器级 E2E 新增 `31-image-parity.e2e.ts`，6 条覆盖四个子区的真实交互、结果下载入口与「尺寸不一致」错误路径。文档同步中英 README（对照表 43→46、短表、怎么选、能力表、工具表、路线图、测试数与 E2E 文件数）、MANUAL、中英演示文档的「6.4 图片处理」小节、SECURITY、CONTRIBUTING、四语工具内说明与 DESIGN 本节。后续全局检查补齐了能力表、工具表与演示文档三处遗漏，并加回归锁钉住。

## 53. 合并后全局文档检查：把"登记缺口"变成锁

**背景**：#627（语义时间）/ #628（图片体检）合并后用户按惯例要求全局检查文档。上一轮各 PR 已同步了对照表、怎么选、MANUAL、四语工具内说明、DESIGN 与 SECURITY，但复查发现三处登记缺口：中英 README 的**能力对比表**、**17 个工具表**、**中英演示文档 6.1/6.4 小节**都停在合入前的功能清单——这三处恰恰是用户读 README 和演示页时最先看到的地方。

**决策**：不改任何功能代码，只补文档登记 + 加回归锁。具体：
1. 路线图把两条已合入条目从"进行中 / 计划中"正名为"已合入 master（待发版）"，章节标题同步为"已合入 master / 进行中 / 计划中"，避免"已完成却挂在计划区"的自相矛盾；当时 News 仍只讲已发布的 v1.7.3，口径不变；v1.7.4 发版时两组条目已归入正式版本段。
2. 能力表补语义时间与图片体检两行；工具表两行带上新子能力；演示文档 6.1/6.4 更新过时的"11 个子工具/七项"，补新 tab 的用法、注意事项与"动图演示到哪、新 tab 未录入动图"的说明（符合演示素材规范的三段式与诚实标注）。
3. 新增 6 条回归锁：`test_capability_table_lists_semantic_time_and_image_inspection`、`test_tool_table_lists_new_tabs`、中英各一条 `test_new_tabs_are_documented_in_demo`，全部做负向验证（改动前版本会失败、复原后通过）。检查范围限定在对应 details 块/小节正文内，避免别处出现同名能力就假通过。

**验证**：全量 1280 passed（1274 + 本轮 6 条文档锁）。文档数字口径同步到 1280；历史轮次（第 51/52 节的 1256/1274）按惯例保留，不回改。


## 54. 对标 MyIP / ip2region / weppos/whois：IP 语义层

**背景**：IP 工具已有单查 / 批量 / IPv4 转换 / 资产扩展四块，但缺三件测试工程师常用的本地能力：算网段、从整段日志里揪 IP、并列核对多源归属；WHOIS 也只是没有落地入口。三个参照项目各有所长：MyIP 的 IP 卡并列、快照 diff、批量日志定位与本地子网计算；ip2region 的 `国家|省份|城市|运营商|ISO` 五字段与统一查询接口；weppos/whois 的对象分类、服务器提示、5 秒超时纪律与结构化解析。

**决策**：新增 `utils/ip_parity.py` 纯函数模块 + `ui/components/ip_semantics_panel.py` 薄接入，IP 查询页加第 5 个 tab。只取语义，不搬实现：
1. **子网计算**：CIDR / `IP 掩码` → 网络地址、掩码、反掩码、广播地址、首末可用地址、地址总数；IPv6 明确不显示掩码与广播；附 EUI-64 推导（只支持 /64，U/L 位翻转 + `ff:fe`）。不是在线子网计算器，不访问网络。
2. **日志提取 IP**：按 token 线性扫描，IPv4 精确 token + IPv6 候选解析，去重并计出现次数，按 /24（IPv4）或 /64（IPv6）聚合。上限 20 万字符 / 200 个唯一 IP，超出截断并提示；不把日志发到第三方情报服务。
3. **归属对照**：按 ip2region 五字段格式归一（字段内竖线替换为斜杠，缺字段填「未知」），两个来源逐字段并列，标出分歧字段。只是格式与一致性检查，不捆绑 xdb、不承诺归属精度。
4. **WHOIS 解析**：识别域名 / TLD / IPv4 / IPv6 / ASN 并给服务器提示与 5 秒超时建议；解析用户粘贴的原始文本为字段、状态、域名服务器。明确不联网，不替用户查注册局。

**取舍**：MyIP 的全球探针、浏览器指纹、DNS/WebRTC 泄漏、网络测速与 PWA 都不做——它们要后端、浏览器能力或第三方服务，和「本地可审计」冲突；ip2region 的 xdb 数据不随包分发；weppos/whois 的 Ruby gem 与真实网络查询不引入。WHOIS 没有统一字段标准，只认常见英文/中文字段名，正式结论以注册局原始返回为准。

**验证**：17 条 `test_ip_parity.py` 单测 + 1 条页面 AppTest 锁；E2E 新增 `32-ip-semantics.e2e.ts`（7 条：页签可达、正路径、非法前缀、EUI-64、日志聚合、归属分歧、WHOIS 分类/解析/伪协议拒绝），并回归 `12-ip-lookup.e2e.ts` 4 条全过。全量 1302 passed（1280 + 17 单测 + 1 页面锁 + 2 条文档双向登记锁 + 2 条工具内说明锁）。文档同步中英 README（对照表 46→49、短表 5 项、怎么选、能力表、工具表、路线图、E2E 文件数 31→32、当前测试数）、MANUAL、四语工具内说明与注意事项、中英演示文档 6.3、DESIGN、SECURITY / CONTRIBUTING 中英。历史轮次（第 51/52/53 节的 1256/1274/1280）按惯例保留，不回改。

## 55. 对标 k6 / Locust / Apache JMeter：性能语义层

**背景**：接口性能测试页已有完整的 JMeter 风格执行骨架（测试计划树、线程组、CSV 参数化、事务、断言、定时器、8 个监听器、HTML/JSON/CSV 导出），执行能力不是缺口。缺的是「执行前把负载算清楚」和「执行后把结果判定清楚」：k6 把 stages 与 thresholds 写成代码，Locust 强调先设计 load shape / wait_time，JMeter 的 Aggregate Report 会给出长尾与错误分布，但现有页面只把数字摆出来，没人告诉用户该盯哪个数。

**决策**：新增 `utils/performance_parity.py` 纯函数 + `ui/components/performance_semantics_panel.py` 薄接入，在既有压测页 Listener Dock 上方加一块「性能语义层」，四个子区不改任何既 execution/监听行为：
1. **负载计划**：解析 k6 风格 `30s 10 / 1m 20 / 20s 0`，按梯形积分逐段估算 VU、时长、请求量；两套曲线并列对照只标差异、不判优劣。
2. **阈值门禁**：白名单解析 `p95 < 500` / `error_rate < 1%` / `rps > 10`，对上一次结果逐条给实测值、目标值与 Pass/Fail，最后给一个总门禁结论。`error_rate` 统一按百分比口径，`error_rate < 0.01` 明确表示 0.01%，避免 k6 比例写法被误读成 1%。
3. **报告体检**：从 P95/均值、最大值/P95、错误率、样本量提炼可行动提示；st.dataframe 是 canvas 渲染，提示写在 metric 与 caption 里，不塞进表格。
4. **配置估算**：按线程组并发 / Ramp-Up / 循环 / Think Time 估每秒新增 VU 与迭代总量，提前发现 Ramp-Up=0 这类易把客户端当瓶颈的配置。

**取舍**：不执行 JS 场景脚本（k6 tests-as-code）、不启动分布式 worker 或实时 Web UI（Locust）、不引入多协议采样器与录制器（JMeter）；不采集系统指标、不对接 Grafana Cloud、不做 P95 的精确直方图算法。所有估算都明说是容量规划值而非实测；阈值与负载阶段用手写字符扫描（不用 eval、不编译用户正则），规避 CodeQL 报的多项式回溯（Polynomial regular expression）——首版用固定正则，CI 的 CodeQL 在 `_STAGE_TEXT` 与 `_THRESHOLD_PATTERN` 上各报一条 high，改成逐字符扫描后每个字符只消费一次；输入有段数/阈值数/时长/VU/字符等上限，粘贴大段配置不会卡页面。

**验证**：21 条 `test_performance_parity.py` 单测 + 4 条页面 AppTest 锁；E2E 新增 `33-performance-semantics.e2e.ts`（6 条，覆盖入口、负载计划正路径、非法阶段、无结果提示、零样本体检、定时器策略边界），并回归 `13-api-performance.e2e.ts` 4 条全过。全量 1329 passed（1302 + 21 单测 + 4 页面锁 + 2 文档锁）。文档同步中英 README（对照表 49→52、短表 5 项、怎么选、能力表、工具表、路线图、E2E 文件数 32→33、当前测试数）、MANUAL、四语工具内说明与注意事项、DESIGN、SECURITY / CONTRIBUTING 中英。历史轮次（第 51/52/53/54 节的 1256/1274/1280/1302）按惯例保留，不回改。

## 56. 对标 Strix / Astra / VulnAPI：安全语义层，只做本地清单与判定，不做扫描与利用

三款都是 API/应用安全扫描工具，强项在「发现真实漏洞」。本工具已有注册式规则引擎（被动审计、低风险基线探测、OWASP 清单、Nuclei 模板），不做重复建设。这一轮只把它们**表达层**的好用之处落进 `utils/security_parity.py` 纯函数与一个薄面板，坚持不发包、不执行攻击动作。

**取什么**：
1. **VulnAPI 的 discover / CVSS / 密钥纪律**：从接口路径匹配 well-known 路径、契约文档、运维端点与暴露文件，生成「待人工核实」的攻击面清单，并对 Swagger / GraphQL / Actuator 等做技术指纹线索；风险分级取 CVSS 0–10 区间与 OWASP 高风险类别的表达，按严重级别基础分 + 证据线索加权，明说不是官方 CVSS 评分；配置项只认 `env:` / `file:` / `command:` / `oauth2:` 引用，明文 Token 直接标「疑似明文」。
2. **Astra 的认证流自动检测 / CI 门禁**：按 login / logout / refresh / reset / register / MFA 关键词检查接口清单覆盖，给出缺口与复核要点；把「不允许 critical、高危不超过 N 条」写成逐条 Pass/Fail 的 CI 门禁。
3. **Strix 的多智能体分工 / PoC 验证**：把侦察 → 验证 → 复核 → 回归四阶段与每阶段护栏写成计划；证据体检把「占位文案 / 证据过短 / 缺目标 / 缺建议」标成「需补证」，呼应「真实 PoC 才算发现」的降误报思路。

**为什么这样切**：安全扫描的真价值在发包与利用，那部分要么需要授权环境、要么需要外部引擎，与本工具「本地、确定性、零安装」的定位冲突。语义层只做**能本地判定**的部分：能不能列清单、能不能分级、能不能判门禁、证据够不够复核，且每个结论都标注「不是官方评分 / 不是真实漏洞 / 需人工复核」。面板五个子区互不触发对方的动作，只读 session 里已执行动作产生的 findings。

**护栏**：全部输入有长度、条数与数值上限（findings 500、配置 2 万字符、发现候选 40 条等）；文本解析逐字符/子串扫描，不用 `re`、不用 `eval`，避免 ReDoS 与代码注入；discover 只拼展示路径、校验 Base URL 只接受 http/https 且拒绝 userinfo；密钥审计不读取引用指向的文件或环境变量，只做本地文本匹配。

**验证**：31 条 `test_security_parity.py` 单测 + 6 条 `test_api_security_semantics_page.py` AppTest；E2E 新增 `34-security-semantics.e2e.ts`（5 条，覆盖五子区可见、discover 清单、风险分级 + 门禁、密钥安全/明文、非法门禁优雅提示），并回归 `14-api-security.e2e.ts` 4 条全过。全量 1370 passed（1329 + 31 单测 + 6 页面锁 + 4 文档锁）。文档同步中英 README（对照表 52→55、短表 5 项、怎么选、能力表、工具表、路线图、E2E 文件数 33→34、当前测试数）、MANUAL、四语工具内说明与注意事项、DESIGN、SECURITY / CONTRIBUTING 中英。历史轮次（第 51–55 节的数字）按惯例保留，不回改。

## 57. 对标 Swagger UI / Scalar / MSW / Karate：API 协作语义层，只做文档与场景计划，不渲染不发包

四款都是「API 生命周期工具」，强项分别是规范可视化与试调用、现代文档与代码生成、网络层 mock、Gherkin 驱动的一体化测试。本工具的接口研发辅助已有标准化导出、变更分析、文档体检、断言模板、Mock 服务、代码片断七个能力，这一轮只补它们**表达层**好用的部分，不引入前端运行时、Java 或网络拦截。

**取什么**：
1. **Swagger UI / Scalar 的兼容矩阵与示例视角** -> `inspect_spec_dialect` 识别 Swagger 2.0 / OpenAPI 3.0.x / 3.1.x / 3.2.0 与 JSON Schema / AsyncAPI 方言，给出「能否被 Swagger UI 渲染」的本地提示；`audit_example_values` 用只读子串计数看 example / schema / path 线索是否齐全。明说不是官方 Schema 校验、不解析 `$ref`、不渲染任何页面。
2. **Scalar 的多语言代码示例视角** -> `plan_code_example_matrix` 按接口 × 语言（cURL / requests / fetch / Go / Karate）列出覆盖计划与缺失项；真实代码片段继续由既有的 `InterfaceDevTools.generate_request_snippet` 生成，本层不拼可执行脚本。
3. **MSW 的 request handler 视角** -> `plan_mock_scenarios` 把接口编成 method + 路径 + 场景（成功 / 空数据 / 错误 / 延迟）的 handler 计划，提示路径参数与重复路由；不启动 mock 服务、不拦截真实请求、不执行用户脚本。
4. **Karate 的 Gherkin + match 视角** -> `build_karate_outline` 为单接口生成 Given/When/Then 骨架与 match 断言线索，Examples 只做本地数据驱动提示；不执行 DSL、不依赖 JVM。

**为什么这样切**： Swagger UI / Scalar 的价值在渲染与试调用，MSW 的价值在真实拦截，Karate 的价值在执行测试——三者都需要外部运行时或网络动作，与本工具「本地、确定性、零安装」的定位冲突。语义层只做**能本地判定**的部分：这份文档属于哪个方言、能不能被渲染、示例字段缺不缺、要出哪些语言的示例、mock 场景怎么排、断言线索有哪些，且每个结论都标注边界。面板四个子区互不触发对方动作，只读会话中已有的接口清单或用户粘贴的本地文本。

**护栏**：所有输入有长度与条数上限（文档 20 万字符、接口 500、场景 12、示例 50 行等）；字段提取与路径计数用手写子串/逐行扫描，不编译用户正则、不用 `eval`，避免 ReDoS 与代码注入；Base URL 只接受 http/https 且拒绝 userinfo；不读取文件、不访问环境变量、不发请求。

**验证**：32 条 `test_api_dev_parity.py` 单测 + 7 条 `test_api_dev_semantics_page.py` AppTest；E2E 新增 `35-api-dev-semantics.e2e.ts`（6 条，覆盖四子区可见、规范体检、语言覆盖计划、Mock 场景、Karate 骨架、非法 Base URL 优雅提示），并回归 `15-api-dev-tools.e2e.ts` 4 条全过。该轮全量 1415 passed；当前版本全量 1417 passed（v1.7.6 基线 1415 + #641 文本对比采样保护新增单测 2 条）。文档同步中英 README（对照表 55→59、短表 5 项、怎么选、能力表、工具表、路线图、E2E 文件数 34→35、当前测试数）、MANUAL、四语工具内说明与注意事项、DESIGN、SECURITY / CONTRIBUTING 中英、SCREENSHOTS 中英。历史轮次（第 51–57 节的数字）按惯例保留，不回改。
