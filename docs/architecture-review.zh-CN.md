# qa-toolkit 架构审视：语言、分发与界面

结论先放这儿：**这套工具现在最贵的地方，跟 Python 语言本身没关系**。换语言能解决的是「报告渲染」和「零依赖分发」两件事，其余大半收益来自拆依赖、补打包入口、让 CI 真的跑测试。

> **落地状态（2026-12-02 二次更新）**：第二节 1-6 项与第五节「剩余工程项」已全部收口（依赖漏洞、CodeQL triage、Dockerfile 本地构建验证与多阶段分离、GHCR 双 target 缓存分层见 DESIGN 第 38 节）。第三节 TypeScript 报告查看器随 PR #515 合并；1-4 项（拆依赖、去 pandas 顶层导入、pyproject + console_scripts、CI pytest）随 PR #516 落地，CodeQL 加 `javascript-typescript` 矩阵、`.gitattributes` 修正语言统计一并完成；第 5 项 Dockerfile 多阶段 UI/CLI 分离、资产按 target 精简、`COPY --chown` 减层、GHCR 双 target + 独立 cache scope 已随后续 PR 落地；第 6 项「zip 里没有 HTML 报告」在查看器那轮已修。实测：干净 venv 全量安装从 1004.8 MB 降到 602 MB（73 个包），只装 core 是 74 MB；依赖升到 patched 版本后全量 pytest 仍全绿。注意：`requirements-ui.txt` 初版注释称 pyarrow 升到要求 NumPy 2 的版本会导致组件报错，实测 `pyarrow==23.0.1 + numpy==1.26.3` 在 macOS / Linux 容器下都能正常导入并跑完全量测试，该约束已解除。详见 DESIGN 第 36、37、38 节。

## 一、成本到底在哪

三路只读调研的实测数据（本机 `.venv` / 源码扫描，非估算）：

| 项 | 数值 | 来源 |
|---|---|---|
| site-packages 全量 | **1004.8 MB** | `.venv/lib/python3.12/site-packages` 实测 |
| 其中源码零引用的包（含传递依赖） | **583 MB** | 全仓库 `*.py` import 扫描：matplotlib、seaborn、opencv-python、scikit-image、pymupdf、pdf2image、SQLAlchemy、mysql-connector-python、xlrd、xlwt、XlsxWriter、tqdm、psutil |
| UI 专属组 | 196.8 MB | streamlit 传递链 + cropper + Pillow |
| CLI 执行核心当前实占 | 134.7 MB | `api_test_core.py:17` 顶层 `import pandas as pd` 拖进来的 |
| 去掉 pandas 顶层导入后 | **约 5 MB** | 真正只依赖 requests + PyYAML |
| `assets/` | 86 MB，其中 `PingFang.ttc` 单文件 74.3 MB | `Dockerfile:26-31`，`.dockerignore` 没排除 |
| apt 层 | tesseract / poppler / libgl1，服务 3 个零引用包 | `Dockerfile:11-17` |

几个容易被忽略的结构性问题：

- **没有打包入口**。全仓库没有 `pyproject.toml` / `setup.py` / `console_scripts`，`Dockerfile` 只 `COPY src/`，既不 `pip install .` 也不设 `PYTHONPATH`。所以镜像里 `python -m qa_toolkit.cli` **根本导入不了包**——CLI 现在只靠根 `streamlit_app.py:6-8` 的 `sys.path.insert` 在 UI 场景下活着。谈「可分发 CLI 产物」之前，这一步是硬门槛。
- **CI 没有跑 pytest**。81 个测试文件、`pytest.ini`、`pytest==8.3.5` 都在仓库里，三个 workflow（CodeQL / keep-awake / publish-ghcr）没有任何一个执行测试；镜像还装了 pytest 却把 `tests/` 用 `.dockerignore` 排除了。
- **一份 requirements 同时喂四张嘴**：UI、17 个工具页、CLI、容器。任何一个 UI 依赖变动都会让 `Dockerfile:22-23` 整层缓存失效、重装 1 GB。`requirements.txt:3-6` 为了一个 UI 表格组件把 numpy / pandas / pyarrow 整个数据栈锁死，CLI 不该背这个约束。
- **界面这边，性能其实做得不错**。17 个工具页是 lazy import（`streamlit_app.py:65-96`），冷启动不会加载全部 39 个包；CSS 压缩、SVG 图标、词库快照都有 `lru_cache`；3 个 iframe 合并成 1 个。继续加缓存收益很小。

## 二、跟语言无关的，收益反而最大

按单项收益排序，这些换什么语言都解决不了，应该单独一个 PR 做掉。括号内为 2026-12-02 的落地状态：

1. **删 13 个零引用包 + 拆 requirements 分组**（`requirements-core.txt` / `requirements-ui.txt` / 可选 extras）。直接减 583 MB 安装体积与下载解压时间。**（已落地：全量清单删 13 包，三层拆分，干净 venv 实测 602 MB / 73 包）**
2. **修 `api_test_core.py:17` 的 pandas 顶层导入**。全文件实际只有 3 处 `pd.` 用法（`parse_excel` / `build_excel_template_bytes` / `_is_empty_value`；初版报告误记为 13 处），改成 2 处惰性导入 + 1 处标准库判断后，CLI 核心不再背负 130 MB 数据栈；顺带删掉 `report_generator.py` 一行从未使用却间接强依赖 Streamlit 的顶层 import。**（已落地：core-only venv 74 MB 即可 import 全链路并跑 CLI 子命令）**
3. **补 `pyproject.toml` + `console_scripts`**，Dockerfile 里 `pip install .`。没有这一步就没有可分发产物。**（已落地：`qa-toolkit` 命令、wheel 内含查看器 HTML / i18n 词库 / prompt YAML，Dockerfile 改为 `pip install --no-deps .`）**
4. **CI 加 workflow 跑全量 pytest**。**（已落地：`tests.yml` 在 PR / master push 跑全量并冒烟 CLI；CodeQL 改为 `[python, javascript-typescript]` 矩阵。注意上线时实测 917 条测试里有 18 处 `AppTest` 与若干 pandas/PIL/reportlab 引用（现为 929 条），只装 core 跑不全，因此 CI 装的是全量清单而非 core——这是与初版建议不同的修正）**。**（补充更正：`publish-ghcr.yml` 早已带 `cache-from: type=gha` 与 `cache-to: type=gha,mode=max`，本报告初版说「`mode=max` 缓存分层仍未做」是不准确的；真正缺的是按 target 拆成互不覆盖的 `scope`，已随后续 PR 补上）**
5. **Dockerfile 减层**：CLI target 不 COPY `assets/`、不装 apt；UI target 只 COPY 运行时真正需要的字体与图片（不 COPY 12 MB 截图与 macOS 版 tesseract 二进制）；`COPY --chown` 代替 `chown -R` 独立层；UI 与 CLI 用多阶段目标分开。**（已落地：初版「assets/ 仍 COPY，因报告生成要用中文字体」的理由也不准确——PDF 报告用的是 reportlab 内置 `UnicodeCIDFont("STSong-Light")`，真正读 `assets/fonts/PingFang.ttc` 的是图片水印工具，且有系统字体回退链。所以 CLI target 可以完全不带 assets，UI target 只保留字体与作者头像所需的图片）**。同时修掉本地构建才暴露的真 bug：pip 安装后 `paths.py` 在 import 阶段 `mkdir` 只读的 site-packages 父目录会抛 `PermissionError`，导致镜像里 `run` / `replay` / `bundle-report` 实际全跑不了——现由 `QA_TOOLKIT_ROOT` 指向可写目录并让目录初始化对只读环境容错。
6. **顺手修一个实现偏差**：`bundle-report` 只传 `test_results` 给 `get_export_items`，`_default_html_exporter` 依赖 `html_bytes` 被跳过，zip 里其实**没有 HTML 报告**。**（已在 TypeScript 查看器那轮修复：`bundle-report` 现在写入 `report_viewer.html`）**

## 三、值得引入别的语言的地方

### 选了：报告渲染层，TypeScript

理由不是「TS 比 Python 快」，而是**这段活本来就该在浏览器里做**：

- 现状是 `report_generator.py:244-782` 用 Python f-string 拼 500+ 行 HTML，交互靠内联原生 JS（`showCase` / `drawPieChart`），数据烘焙死在字符串里。想加个搜索、折叠、四阶段 trace 时间线、失败修复建议跳转，都得继续在 Python 里拼字符串。
- 数据契约已经现成：`results.json`、`{case_id}_trace.json` 四阶段 JSON（`DESIGN.md:250-254` 明写「浏览器/报告层直接渲染即可」）、失败归类的 `help_url`/`help_hint`。不需要新建 API。
- 产物是**单个自包含 HTML**：内联 CSS + 内联 JS + 内联数据，双击即开、离线可用、用户零安装。不引入 Node 运行时、不改 Streamlit、不碰现有测试套件。
- 构建用 Node 22 内置的 `module.stripTypeScriptTypes`，**零 npm 依赖**；构建产物提交进仓库，所以 `pip install` 的用户完全不需要 Node。

这是把 Python 拼 HTML 的那部分职责「替代」掉，同时保留旧 HTML 通道并行，属于渐进替换，不是大爆炸。

### 没选：全量换 TS 前端

代价实测：要重写 `streamlit_app.py`(744 行) + `ui/pages`(17573 行) + `ui/components`(4150 行) ≈ **2.25 万行**，还要清理 core 里 4 处反向 Streamlit 依赖、从零新建 HTTP API 层（现在没有任何 Web 框架）、把 103 处 `st.rerun()` 和约 397 个 `session_state` key 换成类型化状态机。真正痛的是交互模型（整页 rerun、`st.fragment` 0 处、`st.cache_resource` 0 处、iframe realm 竞态、i18n 靠 monkey-patch 20+ 个 `st` 方法），不是渲染性能。全量重写不划算；真要做，也应该按「报告查看器 → 首页导航 → 复制按钮 → 简单工具页 → 复杂工具页」逐块迁。

### 没选：Go/Rust 重写执行内核

有个决定性发现：**现有架构本来就是「Python 生成 → 子进程 → stdout 逐行 `CASE_RESULT::<json>` → Python 归并」**（`api_test_core.py:2881-2971`），子进程只是恰好是 `python run_interfaces.py`。生成的脚本自包含，只硬依赖 `requests`，不依赖 `qa_toolkit` 包。所以换语言不用改架构，只换那个子进程。

但全量替换要复刻 `runtime(885 行)` + `RUNTIME_SOURCE(605 行)` + `assertion_rules(453 行)` ≈ 2500 行，还要逐节点对齐 `ast` 白名单、jsonschema 错误摘要、Faker provider、Fernet 密文、`type(x).__name__` 错误文案——这是双实现语义漂移，16 个直接引用 core 的测试文件和 UI 边界行为都会漂。Python 侧 `generate_test_cases`（4000+ 行归一化/解析/限额/脱敏）无论如何都得保留，二进制省不掉 Python 进程。**得不偿失。**

垂直切片（HTTP + 状态码 + 期望响应 + 结果输出，约 300-500 行）作为新增 `--mode native` 是划算的，但前提是有「CI 免装 Python」这个硬需求。本机没有 Go/Rust 工具链，这条路留到需求明确时再做；眼下先砍依赖，收益比它大得多。

### 明确不做

整体重写成 Node/TS 全栈、引入浏览器引擎（对标 Playwright/Cypress 时已定）、MITM 拦截、只做胶水却多一个运行时、为了「多语言」而多语言。

## 四、这轮落地了什么

- 新增 `web/report-viewer/`：`viewer.ts`（类型化渲染）、`shell.html`（内联样式）、`build.mjs`（Node 内置 TS 剥离 + 内联，零 npm 依赖）、构建产物 `report_viewer.html`。
- Python 侧 `reporting/report_viewer.py`：把 `results.json` 与 trace 附件一起内联进单 HTML，处理 `</script>` 转义，模板缺失时优雅降级。
- CLI 新增 `report-viewer` 子命令；`bundle-report` 把 viewer 写进 zip，顺手补上「zip 里没有 HTML」的偏差。
- 查看器能力：统计卡、状态/文本/标签筛选、用例详情、四阶段 trace 时间线、失败归类与修复建议链接、环境分组、Flaky/poll/retry/xfail 标记，全离线无外链。

## 五、建议的下一步顺序

1. ~~先做第二节的 1-3（拆依赖 + 去掉 pandas 顶层导入 + 打包入口）~~ **已完成**（PR：依赖分层 / 打包 / CI）。
2. ~~再补 CI pytest workflow，让全量测试在 PR 上真的跑起来~~ **已完成**（`tests.yml`，上线时 917 passed，现为 929 passed）。
3. 如果之后确实需要「CI 里不装 Python 也能跑集合」，再做 `--mode native` 垂直切片——打包入口已经就位，接起来很便宜。当前 core-only 环境已能跑 CLI 全部子命令，但生成脚本仍用 Python 子进程，这是唯一剩下的硬门槛。
4. 界面若继续 TS 化，从本报告查看器出发，按只读边界逐块迁，不要一次性重写 2.25 万行。
5. ~~剩余工程项：`publish-ghcr.yml` 缓存改分层、Dockerfile 多阶段目标分离 UI / CLI 镜像、CodeQL 对 TS 的 `innerHTML` 告警做 triage~~ **已全部收口（DESIGN 第 38 节）**。triage 结论值得单独记一笔：**该告警从未真实存在**——`javascript-typescript` 分析确实运行过（`fdfd4828` 上 `results_count=0`），全量 17 条 code-scanning 告警全是 `py/*` 且已 fixed / dismissed，`viewer.ts` 的 `innerHTML` 拼装的是经 `escapeHtml()` 转义的片段，链接经 `safeUrl()` 只放行 http(s)。因此不补 `security-extended` 抑制例外，改为在 `build.mjs` 加构建期 XSS 自检（恶意 payload 真实执行渲染函数，破坏转义即构建失败）、`codeql-config.yml` 排除生成产物，并用回归测试锁住防护函数。
