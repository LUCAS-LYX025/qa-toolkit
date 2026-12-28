**简体中文** · [English](README.en.md)

> **文档入口：[完整使用手册](MANUAL.md) · [Cloud 部署指南](DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md) · [在线体验](https://lucas-testtool-online.streamlit.app/)**

<div align="center">

<img src="assets/images/qa_toolkit_logo_skills.webp" alt="QA Toolkit 徽标：电路大脑与测试技能星环（安全/性能/接口/数据/排查/自动化）" width="110" />

# QA Toolkit

<div align="center">

[![Stars](https://img.shields.io/github/stars/LUCAS-LYX025/qa-toolkit?style=flat-square)](https://github.com/LUCAS-LYX025/qa-toolkit/stargazers)
[![Downloads](https://img.shields.io/github/downloads/LUCAS-LYX025/qa-toolkit/total?style=flat-square)](https://github.com/LUCAS-LYX025/qa-toolkit/releases)
[![Release](https://img.shields.io/github/v/release/LUCAS-LYX025/qa-toolkit?style=flat-square)](https://github.com/LUCAS-LYX025/qa-toolkit/releases/latest)
[![Last commit](https://img.shields.io/github/last-commit/LUCAS-LYX025/qa-toolkit?style=flat-square)](https://github.com/LUCAS-LYX025/qa-toolkit/commits/master)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

</div>

## 17 个测试工具，装进一个本地应用

**脚本解决一件事，QA Toolkit 把一件事从造数、执行到验收签字连成一条线。**

**本地运行 · 云端可部署 · 四种界面语言 · 17 个工具开箱即用**

> **📢 News · v1.7.9**：依赖维护，升级 plotly 7.3.0、openai 3.76.1；python-dateutil 与 reportlab 因与 holidays / streamlit 版本锁冲突保持锁定（#646）。全量 1417 条用例通过。详见 [Release Notes](https://github.com/LUCAS-LYX025/qa-toolkit/releases/tag/v1.7.9)。
>
> 操作说明见 [MANUAL.md](MANUAL.md)，界面与功能演示见 [docs/SCREENSHOTS.zh-CN.md](docs/SCREENSHOTS.zh-CN.md)。

<img src="docs/images/demo-navigate.webp" alt="QA Toolkit 操作演示：浏览 17 个工具并切换到其中一个" width="100%" />

内置数据生成 · 测试用例 · 接口自动化 · 性能测试 · 安全基线 · 日志分析 · 文本对比 · 加密解密 · 图片处理等工具

<div align="left">

**从源码运行**

```sh
git clone https://github.com/LUCAS-LYX025/qa-toolkit.git
cd qa-toolkit
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

Windows 用户把 `source .venv/bin/activate` 换成 `.venv\Scripts\activate`（PowerShell 用 `.venv\Scripts\Activate.ps1`）。

源码启动推荐 Python 3.10+，Streamlit 固定 1.65.0、pandas 2.3.3、numpy 2.2.6、pyarrow 25.0.1（版本锁定是为了避开表格组件的兼容问题，同时覆盖已知安全公告的修复版本）。克隆需要 [Git](https://git-scm.com/downloads)。依赖已分层：`requirements-core.txt` 只装 CLI、`requirements-ui.txt` 是界面与工具页、`requirements.txt` 是全量；也可以 `pip install .` / `pip install ".[ui]"` 装成包，用 `qa-toolkit` 命令代替 `python -m qa_toolkit.cli`。详见 [安装与依赖分层](#安装与依赖分层)。

</div>

**[在线体验](https://lucas-testtool-online.streamlit.app/)** | [使用手册](MANUAL.md) | [部署指南](DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md) | [Releases](https://github.com/LUCAS-LYX025/qa-toolkit/releases) | [Issues](https://github.com/LUCAS-LYX025/qa-toolkit/issues)

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.65.0-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![tools](https://img.shields.io/badge/tools-17-4CAF50)](#17-个工具按场景归组)
[![tests](https://img.shields.io/badge/tests-1417%20passed-blue)](#测试)

</div>

---

## QA Toolkit 能为你做什么

| | |
| --- | --- |
| **联调前造一批像样的数据** | 填随机种子生成可复现的用户、订单、地址数据，边界值和异常值也能一起出，导出 CSV / JSON 直接喂给接口 |
| **需求文档变用例初稿** | 贴文本或传原型截图，OCR 提取文字，需求分析助手补覆盖维度，选模型生成 Excel 用例初稿 |
| **跑完的结果有人签字** | 在支持的工具页里，运行记录挂验收工作流，机器逐条检查，语义项由人确认，谁交付的一目了然 |

## 核心理念

<table>
<tr>
<td width="33%" valign="top">

**🔀 场景归组**

**17 个工具按活儿分好组，不用来回开网页。**

- 左侧选工具，右侧干活，结果直接下载
- 造数、用例、接口、日志、安全、文本、杂活全覆盖
- 每个工具页自带文档；部分工具页提供运行记录与验收签字

</td>
<td width="33%" valign="top">

**🛡️ 验收闭环**

**结果不等于交付，签字才算完成。**

- 开工前定验收标准，机器先逐条检查
- 语义类项目标「人工确认」，由签字人担责
- 验收、签字、撤销全程写审计日志
- 产物变更自动标「需重验」，签字不会静默失效

</td>
<td width="33%" valign="top">

**🌐 拿来就用**

**本地一条命令，云端一个链接。**

- 四种界面语言，首访自动定位，随时手动切换
- Cloud 上每 6 小时自动唤醒，不怕休眠
- 敏感配置走 Secrets，不进仓库

</td>
</tr>
</table>

## 快速开始

> 个人工具，开箱即用。AI 生成类功能需要你自己的 API Key；不配 Key 也能用其余工具。

克隆仓库、建虚拟环境、装依赖，然后启动：

```bash
git clone https://github.com/LUCAS-LYX025/qa-toolkit.git
cd qa-toolkit
python3 -m venv .venv
source .venv/bin/activate          # Windows 见上表
python3 -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

浏览器打开 `http://localhost:8501`，左侧是工具切换区，默认停在首页。

### 安装与依赖分层

全量清单已去掉 13 个源码零引用包（约 583 MB），按用途拆成三份：

```bash
# 界面 + 17 个工具页 + CLI + 测试（原有方式，行为不变）
python3 -m pip install -r requirements.txt

# 只跑接口自动化 CLI / 放进 CI 容器：不装 Streamlit 与数据栈，实测约 74 MB
python3 -m pip install -r requirements-core.txt
python3 -m pip install -e . --no-deps      # 生成 qa-toolkit 命令
qa-toolkit --help

# 等价的打包安装方式
python3 -m pip install .            # 默认只装 CLI 核心
python3 -m pip install ".[ui]"      # 加上界面
```

`pyproject.toml` 提供 `console_scripts` 入口 `qa-toolkit` 与包内数据（查看器 HTML、i18n 词库、prompt YAML），Dockerfile 用 `pip install --no-deps .` 把包真正装进镜像。Excel 导入/模板是可选功能，pandas 改为按需懒加载，不进 CLI 核心依赖。CI 有 `tests.yml` 在 PR 上跑全量 pytest、`codeql.yml` 双语言扫描，另有 `.github/dependabot.yml` 每周自动为依赖与 Actions 升级开 PR。容器镜像拆成 `ui`（Streamlit 界面）与 `cli`（纯命令行，无 UI 栈 / OCR / 资产）两个构建目标，见下方 Docker 段落。

**想用 AI 生成用例？** 在 `.streamlit/secrets.toml` 里配上任意一家模型的 Key（通义千问 / 文心一言 / 讯飞星火 / 智谱 ChatGLM），页面里就能选模型生成。配置模板见 `.streamlit/secrets.toml.example`，真实 Key 不会进仓库。

<details>
<summary><b>在线体验</b></summary>

打开 [https://lucas-testtool-online.streamlit.app/](https://lucas-testtool-online.streamlit.app/)，不用装环境。Cloud 实例是临时的，`workspace/` 里的产物不会长期保存，结果请及时下载。

</details>

<details>
<summary><b>用 Docker 一行启动（无需 Python 环境）</b></summary>

镜像已发布到 GHCR，公开可拉取：

```bash
# 界面版（默认 target：ui）
docker run -d -p 8501:8501 \
  --name qa-toolkit \
  ghcr.io/lucas-lyx025/qa-toolkit:latest

# 纯 CLI 版（不装 Streamlit / OCR / 资产，体积小很多）
docker run --rm -v "$PWD:/data" \
  ghcr.io/lucas-lyx025/qa-toolkit:latest-cli --help
```

浏览器打开 `http://localhost:8501`。界面镜像带 OCR（tesseract）与非 root 健康检查；CLI 镜像只带接口自动化执行链，适合放进 CI 或本地脚本。想固定版本可把 `latest` 换成 `v1.7.9`（CLI 版对应 `v1.7.9-cli`）。本地构建两个目标：

```bash
docker build --target ui  -t qa-toolkit:ui  .
docker build --target cli -t qa-toolkit:cli .
```

容器里通过 `QA_TOOLKIT_ROOT=/app` 让运行时目录落到可写的 `/app`；需要持久化结果时把宿主目录挂到 `/app/workspace`。

</details>

<details>
<summary><b>需要 OCR（识别需求截图）？</b></summary>

额外装系统级 tesseract：

```bash
# macOS
brew install tesseract tesseract-lang

# Ubuntu / Debian
sudo apt install tesseract-ocr tesseract-ocr-chi-sim
```

装完页面会显示「OCR 已就绪」。没装也不影响其他工具的正常使用。

</details>

<details>
<summary><b>部署到 Streamlit Community Cloud</b></summary>

仓库根目录已备好 `streamlit_app.py`、`requirements.txt`、`packages.txt` 三个部署文件。

| 配置项 | 值 |
| --- | --- |
| Main file path | `streamlit_app.py` |
| Python version | `3.12` |
| System dependencies | `packages.txt`（tesseract-ocr、中文语言包、poppler、libgl1） |

Cloud 上没有 Docker / ADB / 模拟器，MobSF 只能用远程服务模式（Secret 里填地址和 Key）。上传和消息体上限已设为 200MB。完整步骤和故障速查见 [部署指南](DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md)。

</details>

## 为什么是 QA Toolkit

把数字工具发给每个人只是第一步，**让工具的输出可信、可复用、可追溯**才是重点。日常测试里通常卡在这几处：

| 遇到的问题 | QA Toolkit 的做法 |
| --- | --- |
| **切换成本高** —— 造数、对文档、看日志各开一个网页，格式还要手动整理 | **一个入口** —— 17 个工具收在一个应用里，结果统一导出 CSV / Excel / JSON / HTML |
| **AI 出得快，复核慢** —— 生成的内容对不对，全靠人肉逐条看 | **验收有标准** —— 10 个确定性检查器先跑一遍，语义项再交给人签字 |
| **做过的事留不下** —— 上次那批数据怎么造的、谁确认的，换个时间就复现不出来 | **运行带记录** —— 每次输入、产物指纹、验收报告和签字都存进 JSONL |
| **工具是英文的** —— 团队里非技术同学用不起来 | **界面跟着人走** —— 简体 / 繁体 / English / 한국어 四种语言，首访自动定位，可随时切换 |

### 大家拿它做什么

几个典型用法——都是工具本身支持的组合，不需要改代码：

| 场景 | 怎么用 | 用到的工具 |
| --- | --- | --- |
| **接口联调前造一批脏数据** | 打开「值不重复 + 20% 留空 + 手机号 138 开头」，一键造出带边界情况的测试账号 | 数据生成（修饰符 + 质量体检） |
| **需求变更后的回归筛选** | 把需求文档丢进测试用例生成器，改版后再跑追踪 Diff，只看受影响用例 | 测试用例生成器 |
| **上线前的安全基线检查** | 导入 OpenAPI 文档跑接口体检，报告贴进上线检查单 | 接口安全测试 |
| **交付物留痕** | 跑完工具打开运行记录，机器检查完由负责人签字，产物指纹锁住版本 | 验收签字 |
| **断网看测试报告** | 把接口执行结果打成单文件 HTML，邮件附件发出去对方双击就能看 | 离线报告查看器 |

这些场景的操作动图见 [界面与功能演示](docs/SCREENSHOTS.zh-CN.md)。

## 工作方式

选工具、出结果、跑验收、签字，都在同一个应用里：

```mermaid
flowchart LR
  A[选工具] --> B[填输入<br/>文档 · 截图 · 参数]
  B --> C[工具执行<br/>本地计算 · AI 辅助]
  C --> D[产出结果<br/>CSV · Excel · JSON · 报告]
  D --> E[运行记录<br/>验收面板]
  E --> F[机器逐条检查]
  F --> G[人工签字确认]
  G --> H[下载交付]
```

| 谁 | 怎么用 |
| --- | --- |
| **测试工程师** | 造数、写用例、对文档、看日志，一个应用里切工具 |
| **接口负责人** | 文档标准化和版本对比，生成脚本跑回归，导出 HTML 报告 |
| **安全同学** | 上线前跑 API 基线、移动端包静态扫描、Web 站点扫描 |
| **项目负责人** | 看运行记录和验收报告，确认哪些结果能交付、谁签的字 |

谁跑的、用了什么输入、验收过没过、谁签的字，都留在记录里。

## 17 个工具，按场景归组

侧边栏切换工具，每个工具页自带说明文档；接口自动化测试、接口性能测试、接口安全测试、IP/域名查询这 4 个工具页还提供 📚 运行记录与验收签字。

| 场景 | 工具 |
| --- | --- |
| 测试设计 | 数据生成 · 测试用例生成器 · 缺陷绩效分析 |
| 接口相关 | 接口研发辅助 · 接口自动化测试 · 接口性能测试 · 接口安全测试 |
| 日志与数据 | 日志分析 · JSON 处理 · BI 数据分析 |
| 文本与内容 | 文本对比 · 字数统计 · 正则测试 |
| 工程杂活 | 时间处理 · 加密/解密 · IP/域名查询 · 图片处理 |

<details>
<summary>展开看每个工具的输入与输出</summary>

| 工具 | 什么时候会用到 | 输出 |
| --- | --- | --- |
| 🧬 数据生成工具 | 联调造数、表单校验、边界值设计；支持不重复/按比例留空/按规则过滤、生成后质量体检、字段模板与主键约束校验 | 文本、CSV、JSON、JSONL / Alpaca / ShareGPT |
| 📑 测试用例生成器 | 需求文本或截图转用例初稿，OCR + 多模型；需求-用例追踪矩阵、覆盖缺口与变更 Diff、6 种测试方法；模板参数注入附加约束，生成后质量体检与失败留痕 | Excel、CSV、Markdown、JSON |
| 📊 缺陷绩效分析 | 统计缺陷处理时效与 SLA，接禅道 / JIRA / TAPD / 云效 | CSV |
| 🔧 接口研发辅助 | 文档标准化、版本对比、Mock 和调试代码（7 种语言）、断言模板；API 协作语义层（规范体检 / 示例语言 / Mock 场景 / Karate 骨架） | JSON、Markdown、脚本 |
| 🤖 接口自动化测试 | 按文档或粘贴 Curl 生成脚本并执行，三层变量作用域 + 前后置脚本打通依赖链，结构化断言/提取选择器，集合可保存复用，JUnit XML 导出，失败归类 + 回归/Flaky + 历史趋势，JSON Schema 契约断言，jq 统一查询，集合目录 YAML 导出，CSV 数据驱动，用例级控制与随机数据，响应快照回归，轮询断言与执行过程留痕，标签筛选与环境矩阵，HAR 回放与噪声字段，CLI/webhook 通知 | 脚本 + HTML / JUnit / CSV 报告 |
| 🚀 接口性能测试 | 轻量压测，多接口顺序执行、CSV 参数化、事务聚合、P50/P90/P95/P99 分位数；性能语义层（负载计划、阈值门禁、报告体检、配置估算） | HTML、JSON、CSV |
| 🛡️ 接口安全测试 | API 基线、APK/IPA/APPX 静态扫描、Web 扫描、Nuclei 模板；安全语义层（攻击面发现、风险分级、认证与证据、CI 门禁、密钥引用） | Markdown、JSON、CSV、PDF |
| 📜 日志分析工具 | 格式自动识别、gzip/zip 导入、级别直方图、标签分面、条件预设、阈值告警、状态码/IP/接口分布与异常洞察 | 统计表、CSV |
| 🧩 JSON 处理工具 | 格式化、校验、JSON 对比、JSONPath 取值 | JSON、文本 |
| 📊 BI 数据分析工具 | 验数与数据可视化：全局过滤联动、计算指标、图表预设与多卡片仪表盘、字段 X-Ray、指标告警、质量诊断与报告导出 | 图表、Excel / CSV / HTML 报告 |
| 🆚 文本对比工具 | 行级/词级差异、差异组导航与行内高亮、JSON 结构差异、ZIP 文件对比 | Unified Diff、结构差异表、文件清单 |
| 🔢 字数统计工具 | 字符/单词/段落统计、词频、重复行诊断、英文可读性评分、日文假名分类、三档阅读时长、社交渠道字数检查 | 多格式导出 |
| 🔣 正则测试工具 | 调表达式、看分组、逐段详解、生成多语言示例 | 匹配结果、token 详解、代码片段 |
| 🕒 时间处理工具 | 时间戳转换、区间计算、日期推算；语义时间（相对时间、日历期、严格解析、ISO 周历） | 时间字符串、语义报告 |
| 🔐 加密/解密工具 | Base64、MD5、SHA、RSA、URL、HTML、Unicode、Hex；自动解码链与配方流水线、Auto Bake、PIM 与密钥文件派生 | 结果文本、解码链、配方中间结果 |
| 🌐 IP/域名查询工具 | IP 归属、域名信息、URL 拆解、批量查询；IP 语义层（子网计算、日志提取、归属对照、WHOIS 解析） | 表格 |
| 🖼️ 图片处理工具 | 格式转换、尺寸调整、裁剪、旋转、加水印；图片体检（属性报告、差异对比、质量阶梯、放大增强） | 图片文件、体检报告 |

</details>

> 每个工具实际长什么样、具体点哪里，见 [界面与功能演示](docs/SCREENSHOTS.zh-CN.md)——17 个工具逐一的「做什么 / 怎么用 / 看什么」，每个工具都配了操作动图和完整截图。（[English version](docs/SCREENSHOTS.md)）
>
> 链路较长的工具有独立深度文档：[接口自动化测试](docs/tools/api-automation.zh-CN.md)（[English](docs/tools/api-automation.md)） · [单文件离线报告查看器](docs/tools/report-viewer.zh-CN.md)（[English](docs/tools/report-viewer.md)）。

## 验收工作流与人工签字

工具跑出结果后，还要判断这结果能不能交付。当前在 **接口自动化测试、接口性能测试、接口安全测试、IP/域名查询** 这 4 个工具页的 **📚 运行记录** 里接了验收面板：机器先按标准逐条检查，人再对语义项签字确认。其余工具页以一次性输出为主，暂不提供运行记录与验收面板（验收引擎本身对所有工具通用，注册自定义工作流后用代码即可调用）。

| | 一次性输出 | 运行记录 | 验收工作流 | 签字交付 |
| --- | :---: | :---: | :---: | :---: |
| **留下输入和产物指纹** | ✗ | ✓ | ✓ | ✓ |
| **机器逐条检查** | ✗ | ✗ | ✓ | ✓ |
| **语义项人工确认** | ✗ | ✗ | ◐ | ✓ |
| **审计留痕、可撤销** | ✗ | ✗ | ✗ | ✓ |

<sub>✓ 支持　◐ 部分支持　✗ 不支持。</sub>

**怎么用**：跑一次工具 → 打开运行记录 → 选工作流 → 点「运行验收」看证据 → 填签字人和说明 → 点「签字确认交付」。需要反悔时点「撤销签字」，审计记录仍保留。

<details>
<summary>内置的四条工作流</summary>

| 工作流 | 适用 | 检查重点 |
| --- | --- | --- |
| 通用交付验收 | 任意工具 | 结果非空、无占位符、无明文凭据 |
| 测试用例交付验收 | 测试用例生成器 | 章节齐全、内容完整度、覆盖度人工确认 |
| 结构化数据验收 | JSON / 结构化结果 | JSON 可解析、无占位符、无凭据 |
| 接口用例交付验收 | 接口自动化测试 | 含请求/断言信息、敏感字段脱敏 |

机器侧由 10 个确定性检查器支撑：`non_empty`、`min_chars` / `max_chars`、`contains_all` / `contains_any` / `not_contains`、`no_placeholder`、`no_secret`、`json_parseable`、`manual`。每条报告带产物指纹（结果文本 SHA-256 前 16 位），确保验收的是当时那份产物。

</details>

<details>
<summary>接入自定义工作流</summary>

不用改页面代码，注册一条工作流即可（同名覆盖要显式 `replace=True`）：

```python
from qa_toolkit.core.workflow_registry import WorkflowSpec, CriterionSpec, register_workflow

register_workflow(WorkflowSpec(
    key="my_team_delivery",
    name="我的团队交付验收",
    tool="数据生成工具",          # 留空表示通用
    steps=("生成结果", "独立校验", "负责人签字"),
    criteria=(
        CriterionSpec("non_empty", "结果非空", "non_empty"),
        CriterionSpec("must_include", "含关键字段", "contains_all", expected=["姓名", "手机号"]),
        CriterionSpec("review", "业务规则确认", "manual"),
    ),
    source="my-team",
))
```

`check` 字段必须是上面 10 个检查器之一；`manual` 类型由签字人确认，不参与机器门槛。详细字段和更多例子见 [MANUAL.md](MANUAL.md) 第 11 节。

</details>

## 与同类方式的区别

- **相比在线工具网站**：不用在十几个站点之间复制粘贴，数据不出本机，结果格式统一。
- **相比自己写脚本**：不用每次重拼命令行，工具页把参数、文档和输出都放在一处，还能导出报告。
- **相比纯 AI 对话**：AI 出的是初稿，这里有确定性的验收检查、人工签字和审计记录，结果能追溯。
- **相比商业测试平台**：轻量、本地优先，不依赖账号体系；需要团队化时再接禅道 / JIRA / TAPD / 云效。

<details>
<summary>能力对比表</summary>

| 能力 | 在线工具站 | 自己写脚本 | 纯 AI 对话 | QA Toolkit |
| --- | :---: | :---: | :---: | :---: |
| 多工具统一入口与导出 | ◐ | — | — | ✓ |
| 本地运行，数据不出机 | — | ✓ | — | ✓ |
| 验收标准内置、机器检查 | — | ◐ | — | ✓ |
| 人工签字与审计留痕 | — | — | — | ✓ |
| 需求截图转用例（OCR） | ◐ | — | ◐ | ✓ |
| 失败归类与回归/Flaky 标记 | — | ◐ | — | ✓ |
| 跨运行通过率趋势 | — | ◐ | — | ✓ |
| JSON Schema 契约断言 | — | ◐ | — | ✓ |
| 接口资产进 Git 评审（集合目录） | — | ◐ | — | ✓ |
| jq 统一查询（断言/提取） | — | ◐ | — | ✓ |
| 用例级开关/失败继续/条件跳过 | — | ◐ | — | ✓ |
| 响应快照回归（示例响应做基线） | — | ◐ | — | ✓ |
| 随机数据 / 一次性口令与敏感变量加密 | — | ◐ | — | ✓ |
| 执行完成 webhook 通知（企微/钉钉/飞书） | — | ◐ | — | ✓ |
| 轮询断言与执行过程留痕 | — | ◐ | — | ✓ |
| 用例标签筛选 / 环境矩阵 / HAR 回放 | — | ◐ | — | ✓ |
| 自包含报告 zip（HTML+附件+JUnit） | — | ◐ | — | ✓ |
| 用例级状态隔离（默认不继承，显式传值） | — | ◐ | — | ✓ |
| 断言级可重试（只重发幂等读取） | — | ◐ | — | ✓ |
| 请求级断言 / 响应夹具 stub | — | ◐ | — | ✓ |
| 失败修复建议链接与附件保留策略 | — | ◐ | — | ✓ |
| 交互式报告查看器（单文件 HTML，离线可用） | — | ◐ | — | ✓ |
| 依赖分层 / 可分发 wheel / CI 全量测试 | — | ◐ | — | ✓ |
| 造数据约束：不重复 / 按比例留空 / 值需满足 | — | ◐ | — | ✓ |
| 造完数据自带质量体检（唯一性/空值/分布） | — | ◐ | — | ✓ |
| 把压测 SLO 写成阈值并自动判 Pass/Fail | — | ◐ | — | ✓ |
| 字段模板先行 + 主键约束校验 | — | ◐ | — | ✓ |
| LLM 评测集导出（JSONL / Alpaca / ShareGPT） | ◐ | ◐ | — | ✓ |
| 回放噪声字段：动态值只校验字段存在 | — | ◐ | — | ✓ |
| 模板参数注入（JSON 附加约束，不改代码） | — | ◐ | ◐ | ✓ |
| 生成质量体检 + 失败尝试记录 | — | ◐ | — | ✓ |
| 日志格式自动识别 / gzip-zip 直接导入 | ◐ | ◐ | — | ✓ |
| 日志级别直方图 / 标签分面 / 条件预设与阈值告警 | — | ◐ | — | ✓ |
| 仪表盘全局过滤联动 / 语义层计算指标（AST 白名单） | — | ◐ | — | ✓ |
| 图表预设与多卡片仪表盘 / 字段 X-Ray / 指标告警 | ◐ | ◐ | — | ✓ |
| 英文可读性评分 / 假名分列 / 社交渠道字数检查 | ◐ | ◐ | ✓ | ✓ |
| 正则逐 token 大白话详解 / 悬停看详情 / 语法速查 | — | ◐ | — | ✓ |
| 坏 JSON 有界容错修复 + 修复动作逐条列出 | ◐ | ◐ | ✓ | ✓ |
| JSON 结构统计 / 树视图 / 子串搜索 | ◐ | ◐ | ✓ | ✓ |
| JSON 对比忽略空格/大小写/数组顺序 + 差异筛选 | ◐ | ◐ | — | ✓ |
| JSONPath 实时查询（输入变化即执行） | ◐ | ◐ | ✓ | ✓ |
| 自动解码链 / 明文可信度 / 线索子串约束 | ◐ | — | — | ✓ |
| Auto Bake 自动运行 / 操作搜索 / 配方分步与中间结果 | ◐ | ✓ | — | ✓ |
| 密钥文件 + PIM 换算迭代次数的 KDF 演练 | ◐ | ◐ | — | ✓ |
| 相对时间 / 日历期与精确时长 / 严格解析 / ISO 周历 | ◐ | ◐ | ✓ | ✓ |
| 图片属性报告 / 尺寸一致才比的差异量化（PSNR）/ 质量体积阶梯 | ◐ | ◐ | — | ✓ |
| IP 子网计算 / 有界日志提取 / 五字段归属并列对照 / WHOIS 文本解析 | ◐ | ◐ | — | ✓ |
| 攻击面发现清单 / CVSS 风格风险分级 / 认证流覆盖 / 证据体检 / CI 门禁 / 密钥引用审计 | — | ◐ | — | ✓ |
| 规范方言兼容体检 / 多语言示例计划 / Mock 场景编排 / Gherkin 断言骨架 | — | ◐ | — | ✓ |
| 中文界面与多语言 | ◐ | — | ✓ | ✓ |
| 开箱即用，无需搭建 | ✓ | — | ✓ | ✓ |

<sub>✓ 支持　◐ 部分支持或因产品而异　— 不支持。按各类方式的常见形态归纳。</sub>

</details>

### 对照知名开源项目

如果你正在用或听说过下面这些项目，这张表说明 QA Toolkit 和它们的关系——定位不同，各有所长。

最近新增的 5 个对照项目：

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Swagger UI](https://github.com/swagger-api/swagger-ui) | OpenAPI 规范可视化与在线试调用（2.0 / 3.0.x / 3.1.x / 3.2.0 兼容矩阵、插件 API、深链接） | 低（静态资源即可托管） | 团队与终端用户看文档、直接在浏览器试接口 | 规范方言识别与兼容矩阵、示例值体检被吸收进 API 协作语义层；不渲染 Swagger UI 页面、不解析 $ref、不做官方 Schema 校验 |
| [Scalar](https://github.com/scalar/scalar) | 现代 API 文档与客户端（OpenAPI 渲染、内置试调用、多语言代码示例、主题插件、OpenAPI 工具链） | 低（可自托管/托管） | 想要好看且能试调用的 API Reference | 多语言示例覆盖计划与「先体检再出示例」流程被吸收进 API 协作语义层；不做文档托管、不生成可运行 SDK、不依赖框架集成 |
| [MSW](https://github.com/mswjs/msw) | 网络层 API Mock（Service Worker 拦截、Express 风格路由、浏览器/Node/E2E 复用同一份 handler） | 中（npm + 浏览器/Node 集成） | 前端联调与前后端解耦的测试 | handler「method + 路径 + 场景」编排、路径参数与重复路由体检被吸收进 API 协作语义层；不启动 mock 服务、不拦截真实请求、不执行用户脚本 |
| [Karate](https://github.com/karatelabs/karate) | 统一测试框架（Gherkin DSL + match 断言 + 内置 mock + 性能，v2 重写为 Java 21） | 中高（要 JVM / Maven） | BDD 风格的 API 自动化与数据驱动 | Gherkin 骨架与 match 断言线索被吸收进 API 协作语义层；不执行 DSL、不依赖 Java 运行时、不做真实用例执行 |
| [Strix](https://github.com/usestrix/strix) | 开源 AI 自主渗透测试（多智能体分工、真实 PoC 验证、修复建议与合规报告） | 高（要接 LLM 与沙箱） | 自动化红队与漏洞验证 | 分阶段渗透计划与「证据充分才算可复核」的降误报思路被吸收进安全语义层；不启动 AI 智能体、不执行利用动作，证据体检只标可复核/需补证 |

<details>
<summary>展开查看完整对照表（59 个项目）与选择指南</summary>

**完整对照表**（按类别分组，共 59 个项目）

> 接口调试与流量

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Hoppscotch](https://github.com/hoppscotch/hoppscotch) / Postman | 接口调试客户端 | 低 | 日常调接口、联调 | 集合管理、多语言 snippet、前后置脚本的思路被吸收进接口自动化 |
| [Bruno](https://github.com/usebruno/bruno) | 开源 API 客户端（Postman 替代品） | 低-中 | 日常调接口、集合 Git 协作 | 「集合即目录」纯文本、JSON Schema 契约断言、CSV 数据驱动、CLI 的思路被吸收进接口自动化 |
| [Keploy](https://github.com/keploy/keploy) | 真实流量录制 / 回放与依赖 mock 平台 | 高（eBPF 或系统 hook） | 零侵入录制真实 API 流量 | 噪声字段归一化与严格作用域思路被吸收进 HAR 回放（不抓包、不做托管 mock） |

> 测试平台与缺陷管理

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [MeterSphere](https://github.com/metersphere/metersphere) | 团队级持续测试平台（用例库 / 评审 / 测试计划 / 缺陷） | 高（需部署 + 中间件） | 多人团队的平台化管理 | 断言选择器、通过率阈值、「变更后需重验」的状态设计被吸收进验收签字 |
| [Cometa](https://github.com/cometa-rocks/cometa) | 企业级测试平台（BDD + 多引擎 + AI） | 高（Docker/K8s） | 团队级 Web/API/移动自动化 | jq 统一查询、步骤级控制、随机数据入变量、响应快照回归的思路被吸收进接口自动化（不做平台壳子） |
| [MantisBT](https://github.com/mantisbt/mantisbt) | 经典缺陷跟踪系统（PHP + DB） | 高（部署 + 数据库） | 团队缺陷全流程管理 | 默认配置与用户覆盖分层、升级前备份纪律被吸收进分层配置（不做缺陷平台、不引数据库） |

> 测试设计与用例生成

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [ai_test_agent](https://github.com/ywq2019/ai_test_agent) | AI 测试用例生成 | 中 | 用例初稿生成 | Prompt 配置化、需求-用例追踪矩阵被吸收进 AI 测试设计 |
| [gotests](https://github.com/cweill/gotests) | Go 表驱动测试生成器 | 低（go install） | 批量生成 Go 测试脚手架 | 模板参数注入、模板集外置与 golden 回归思路被吸收进用例生成器（不生成 Go 代码） |
| [qodo-cover](https://github.com/qodo-ai/qodo-cover) | 覆盖率驱动的 AI 单测生成（已停维） | 中（要接 LLM 与覆盖率工具） | 单元测试覆盖率补齐 | 生成—校验—留痕闭环与失败原因回灌思路被吸收（不用其 AGPL 代码、不在 CI 跑真实模型） |

> 报告与研发度量

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Allure Report](https://github.com/allure-framework/allure2) | 多语言测试报告引擎 | 中（要接适配器） | 测试结果洞察与汇报 | 失败归类、failed/broken 归因、历史趋势与回归/Flaky 标记、链接模板被吸收进报告与验收 |
| [DevPulse](https://github.com/scalefirstai/DevPulse) | 结果型研发健康度指标平台（KPI + 健康分） | 高（要接 GitHub / Jira / PagerDuty） | 团队级交付健康度持续监测 | 结果型 KPI + 0–100 健康分 + 四档分层 + 跨期偏移护栏被吸收进缺陷绩效分析（不接 DORA 采集器、不做常驻服务） |
| [coverity_metrics](https://github.com/lejouni/coverity_metrics) | Coverity 静态分析指标导出（离线 HTML / ZIP） | 中（要有 Coverity 数据库） | 大规模静态扫描的离线报表与趋势 | 可携带 ZIP 反向渲染、匿名化稳定映射、大表格上限被吸收进报告链（不接 Coverity、不引 Plotly） |

> E2E 自动化框架

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Playwright](https://github.com/microsoft/playwright) | 跨浏览器 E2E 测试框架 | 中（Node + 浏览器内核） | Web UI 自动化与 E2E 套件 | 轮询断言、执行过程留痕、标签筛选、环境矩阵、HAR 回放、自包含报告的思路被吸收进接口自动化（不引入浏览器引擎） |
| [Cypress](https://github.com/cypress-io/cypress) | 浏览器 E2E 框架（命令队列 + 时间旅行） | 中（Node + 浏览器） | 稳定、可诊断的 Web E2E | 用例级状态隔离、声明式可重试断言、请求级断言、响应夹具与 stub、失败修复建议链接、附件保留策略被吸收进接口自动化（浏览器驱动/Time Travel/组件测试/云并行一概不做） |

> 数据与合成数据

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [SDV](https://github.com/sdv-dev/SDV) | 表格合成数据（统计模型生成仿真数据） | 高（ML 依赖 + 建模） | 要大量高仿真表格数据、且能接受模型训练 | 「生成 → 评估」闭环与字段 metadata 思路被吸收进造数质量体检和字段模板；ML 合成模型本身不做 |
| [Faker](https://github.com/fzaninotto/Faker) | 假数据生成库 | 低（pip） | 程序里批量造假数据 | `unique()` / `optional()` / `valid()` 三个修饰符被吸收进造数据三件套（声明式白名单，正则限长防 ReDoS） |
| [audiocraft](https://github.com/facebookresearch/audiocraft) | 音频生成模型集合（MusicGen 等） | 高（GPU + 权重） | 音频/音乐生成 | 每模型独立文档、安装坑前置、代码与权重授权分开的做法被吸收进文档组织（音频生成不做） |
| [distilabel](https://github.com/argilla-io/distilabel) | 合成数据 + AI 反馈管线 | 中（要接 LLM 供应商） | 构造偏好数据集、LLM 评测集 | LLM 评测导出格式（Alpaca / ShareGPT / JSONL）与案例墙写法被吸收；LLM 管线本身不做 |
| [easy-dataset](https://github.com/ConardLi/easy-dataset) | LLM 数据集标注工具 | 低-中（桌面/NPM/Docker） | 大模型数据集整理与标注 | 徽章墙 / News / 视频 Demo 的推广位、按场景分组的功能表被吸收进 README（桌面客户端打包不做） |

> 密码与编码

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [CyberChef](https://github.com/gchq/CyberChef) | 浏览器里的编码/加密工作台（配方、Auto Bake、Magic 识别） | 低（网页 / 单文件） | 逐层拆解未知编码 | Auto Bake、操作搜索、配方分步与中间结果被吸收进加密工具（不做 2GB 文件、断点调试与 URL 分享） |
| [Ciphey](https://github.com/Ciphey/Ciphey) | 自动多层解码工具（搜索解码链 + 明文判定） | 中（CLI） | 不知道用了哪种编码时快速定位 | 有限深度自动解码链、明文启发式评分与线索子串被吸收进「智能解码」（不执行 Brainfuck、不做 hash 爆破） |
| [VeraCrypt](https://github.com/veracrypt/VeraCrypt) | 开源磁盘加密（密钥文件 + PIM 迭代 + 隐藏卷） | 中（安装包） | 跨平台强加密卷 | 密钥文件认证因子与 PIM 换算迭代次数被吸收进 PBKDF2（不生成/读取容器，不承诺隐藏卷能力） |

> 文本对比

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [delta](https://github.com/dandavison/delta) | Git diff 的语法高亮查看器（并排/行号/词级高亮/n 跳转） | 低（apt / brew） | 终端里读代码 diff | 差异组导航、并排行号与行内词级高亮被吸收进文本对比（不做 TUI/键盘操作、不做 Git pager） |
| [difftastic](https://github.com/Wilfred/difftastic) | 基于语法树的结构化 diff（30+ 语言） | 中（Rust 单二进制） | 看重构/换行后的真实语义变化 | 「结构比、解析失败回退」思路被吸收进 JSON 结构差异（不引 tree-sitter、不做 AST 合并/补丁） |
| [WinMerge](https://github.com/WinMerge/winmerge) | Windows 文件与文件夹对比/合并工具 | 低（安装包） | 目录级逐文件核对与合并 | ZIP 文件清单对比与受控忽略项被吸收进文本对比（不做目录树浏览与合并编辑） |

> 日志分析

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [lnav](https://github.com/tstack/lnav) | 终端日志查看器（格式识别 + SQL 查询 + 时间直方图） | 低（brew / apt） | 单机上翻日志、按时间定位异常 | 格式自动识别、自动解压与时间直方图被吸收进日志分析（不做 SQL 控制台、不做实时 tail） |
| [Graylog](https://github.com/Graylog2/graylog2-server) | 集中式日志管理平台（Streams / 搜索 DSL / 告警） | 高（服务端 + 存储） | 团队级日志采集与告警 | 保存查询条件与阈值告警被吸收进日志分析（不做采集 pipeline、不做常驻服务） |
| [Loki](https://github.com/grafana/loki) | 标签索引式日志聚合（LogQL + 指标查询） | 高（分布式部署） | 云原生日志聚合与查询 | 标签分面思路被吸收进日志分析——`key=value` / `[组件]` 提取低基数字段（不做 LogQL、不做对象存储） |

> BI 与可视化

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Superset](https://github.com/apache/superset) | 企业级 BI 平台（Explore / SQL Lab / 语义层 / 仪表盘） | 高（Python + 元数据DB） | 团队自助分析与可视化 | 仪表盘全局过滤、语义层计算指标、保存图表与多卡片仪表盘被吸收进 BI 工具（不做 SQL Lab、不做多租户） |
| [Metabase](https://github.com/metabase/metabase) | 自助式 BI（X-Ray 自动探索 / 问题 / 模型） | 中-高（JAR / Docker） | 业务同学自助查数 | 字段 X-Ray 一键画像与图表推荐被吸收进 BI 工具（不做模型/问题库、不做订阅报表） |
| [Redash](https://github.com/getredash/redash) | 查询驱动的 BI（参数化查询 / 可视化 / 告警） | 中（Docker + 数据源） | 以 SQL 为中心的报告与告警 | 查询告警思路被吸收进 BI 工具——指标上下限阈值，填 0 关闭（不做数据源管理、不做定时邮件） |

> 文本统计与可读性

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Text-Statistics](https://github.com/DaveChild/Text-Statistics) | PHP 文本统计与可读性评分库（音节计数 + 多种年级公式） | 低（Composer） | 英文内容可读性体检 | Flesch / FK 年级 / Gunning Fog 三项评分与音节估算被吸收进字数统计（不做 Dale-Chall / Spache 词表、不做单复数转换） |
| [text-count](https://github.com/sen-ltd/text-count) | 零依赖文本统计网页（假名分类 / 词频 / 渠道字数检查） | 低（静态页面） | 日文与多语文案发布前核对 | 平假名/片假名分列、三档阅读时长与六个渠道上限检查被吸收进字数统计（不做主题切换、不做平台字数权重精算） |

> JSON 处理

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [json_repair](https://github.com/mangiucugna/json_repair) | 修复坏 JSON 的 Python 库（严格快路径 + 启发式补全） | 低（pip） | 模型输出与手工粘贴的坏 JSON 兜底 | 严格解析优先、修复动作可审计、20 万字符与 12 步上限被吸收进「容错修复」（不做 schema 引导修复，也不保证语义等价） |
| [json-formatter](https://github.com/koniz-dev/json-formatter) | 纯前端 JSON 格式化器（校验 / 树视图 / 搜索 / 统计） | 低（静态页面） | 快速看结构与找字段 | 结构统计、树形视图与子串搜索被吸收进解析结果（不做 URL 加载与快捷键，保持本地优先） |
| [JSONify](https://github.com/andy-zhangtao/JSONify) | macOS 原生 JSON 工具（格式化 / 对比 / JSONPath） | 低（dmg） | 桌面端三合一 JSON 处理 | 忽略空格/大小写/数组顺序、仅比较结构、差异筛选与实时查询被吸收进对比与查询页（不做原生 UI 与历史记录） |

> 正则与文本理解

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [RegExr](https://github.com/gskinner/regexr) | 在线正则学习/构建/测试工具（实时匹配 + 悬停看详情 + Reference 速查） | 低（网页） | 边写边学、查语法 | 悬停看每段含义与内置语法速查表被吸收进正则测试的「表达式详解」（不做社区模式库/双引擎切换） |
| [grex](https://github.com/pemistahl/grex) | 从样例字符串生成正则（DFA 最小化 + 重复子串量化） | 低（CLI / Rust 库） | 由样本反推初始正则 | 重复子串量化（`ababab` → `(?:ab){3}`）思路被吸收进示例反推（不做 DFA 状态最小化、不做字符类全量转换） |
| [regex-tester-with-explainer](https://github.com/0xelitesystem/regex-tester-with-explainer) | 正则测试 + token-by-token 大白话解释（单文件离线） | 低（静态页面） | 读懂他人写的正则 | 逐段中文解释、类别着色与引擎差异提示被吸收进「表达式详解」（不做浏览器多主题、不生成正则） |

> 日期与时间

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [dayjs](https://github.com/iamkun/dayjs) | 2kB 轻量日期库（不可变 + 链式 + 按需插件/i18n） | 低（npm 包） | 前端处理日期、相对时间与格式化 | relativeTime、customParseFormat 严格解析、advancedFormat 的 Q/Do/X/x/WW token 被吸收进时间工具「语义时间」（不做链式 API 与浏览器分发） |
| [Joda-Time](https://github.com/JodaOrg/joda-time) | Java 日期时间库（不可变领域模型 + 多日历系统 + 显式时区） | 低（Maven/Gradle） | JVM 项目里替代旧日期 API | Period 与 Duration 分离、ISO8601 周历年的设计被吸收进日历期分解与 ISO 周信息（不做多日历系统，已停维只更新时区数据） |
| [date-fns](https://github.com/date-fns/date-fns) | 200+ 模块化纯函数日期库（一等时区支持 + i18n） | 低（npm 包） | 按需挑函数、tree-shaking 友好的日期处理 | isWithinInterval 左闭右开、eachDayOfInterval 有界枚举、differenceInCalendar* 多口径差值被吸收进区间分析（不做函数库分发与浏览器引擎） |

> 图片处理

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Upscayl](https://github.com/upscayl/upscayl) | AI 图片超分工具（Real-ESRGAN + Vulkan，多模型与前后对比） | 中（需 Vulkan GPU） | 低分辨率图片放大增强 | 前后对比与「能做什么/不能做什么」的诚实边界被吸收进图片工具「放大增强」；只做插值放大 + USM 锐化，不引入 GPU/模型，也不修复失焦 |
| [ImageMagick](https://github.com/ImageMagick/ImageMagick) | 命令行图像处理套件（identify / compare / 变换 / 合成 + 安全策略） | 中（C 构建） | 脚本化批量处理与图像诊断 | identify 属性报告与 compare 的 PSNR/RMSE 量化差异被吸收进「图片体检」；只借语义与指标，不调用外部命令、不引入多格式全量支持 |
| [Squoosh](https://github.com/GoogleChromeLabs/squoosh) | 浏览器本地压缩器（多编解码器 + 质量体积权衡 + 并排对比） | 低（网页） | 选一个够用又省空间的压缩档位 | 质量/体积阶梯与「本地处理不上传」的设计被吸收进「质量阶梯」；不做浏览器/WASM 编解码器分发 |

> 网络诊断与 IP 语义

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [k6](https://github.com/grafana/k6) | 现代负载测试工具（tests as code / stages / thresholds） | 中（Go + JS） | CI 内脚本化压测 | stages 多段负载曲线与 thresholds Pass/Fail 门禁被吸收进性能语义层；不执行 JS 脚本、不采集系统指标、不对接 Grafana Cloud |
| [Locust](https://github.com/locustio/locust) | 纯 Python 负载测试（HttpUser / task 权重 / hatch rate / 实时 Web UI） | 中（pip + Python） | 高并发用户行为模拟 | wait_time 与 load shape 的负载设计思路被吸收进配置估算与并列曲线；不启动分布式 worker、不做实时 Web UI |
| [Apache JMeter](https://github.com/apache/jmeter) | 老牌负载测试平台（测试计划树 / 线程组 / 监听器 / 聚合报告） | 中（JDK + GUI） | 多协议、可录制的压测工程 | 既有测试计划树与监听器就是 JMeter 风格；本次补的报告体检把长尾与错误率做成可行动提示，不做多协议与分布式压测 |
| [MyIP](https://github.com/jason5ng32/MyIP) | 一站式 IP 工具箱（多源 IP 卡、WebRTC/DNS 泄漏、网络测速、WHOIS、子网计算器） | 中（需自托管） | 完整的网络排查与隐私诊断工作台 | 子网计算、日志批量提取、多源并列对照与快照 diff 的设计被吸收进「IP 语义层」；不做全球探针、浏览器指纹、网络测速与 PWA，全部本地计算 |
| [ip2region](https://github.com/lionsoul2014/ip2region) | 离线 IP 归属地库与 xdb 数据框架（十微秒级、IPv4/IPv6 统一接口） | 低（库 + 数据） | 离线、批量归属查询 | 国家\|省份\|城市\|运营商\|ISO 五字段格式被吸收进「归属对照」；不捆绑 xdb、不承诺数据精度，只做格式归一与多源并列 |
| [weppos/whois](https://github.com/weppos/whois) | 纯 Ruby WHOIS 客户端与解析器（按对象自动选服务器、5 秒超时、字段解析） | 低（gem） | 域名/IP/ASN 注册信息查询 | 对象分类、服务器提示、超时纪律与结构化字段被吸收进「WHOIS 解析」；只解析粘贴文本，不联网、不宣称等价注册局结论 |

> API 文档与协作

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Swagger UI](https://github.com/swagger-api/swagger-ui) | OpenAPI 规范可视化 + 交互式试调用；维护 2.0/3.0/3.1/3.2 兼容矩阵，支持插件与深链接 | 低（静态资源） | 给团队和 API 消费者看文档、在线试接口 | 规范方言/版本识别与兼容矩阵、example/schema 示例值体检吸收进 API 协作语义层；不渲染页面、不解析 $ref、非官方校验器 |
| [Scalar](https://github.com/scalar/scalar) | 现代 API Reference 与客户端，OpenAPI 渲染 + 内置试调用 + 多语言代码示例 + 主题插件 | 低（自托管或托管） | 好看且能直接试调用的 API 文档 | 多语言示例覆盖计划吸收进 API 协作语义层；不做文档托管、不生成 SDK、不绑定前端框架 |
| [MSW](https://github.com/mswjs/msw) | 网络层 API Mock，Service Worker 拦截 + Express 风格路由 + 浏览器/Node/E2E 复用同一份 handler | 中（npm 集成） | 前端联调与依赖解耦测试 | method + 路径 + 场景的 handler 编排、路径参数与重复路由体检吸收进 API 协作语义层；不启动服务、不拦截请求、不执行用户脚本 |
| [Karate](https://github.com/karatelabs/karate) | Gherkin DSL + match 断言 + 内置 mock + 性能的统一测试框架（v2 基于 Java 21） | 中高（JVM/Maven） | BDD 风格 API 自动化与数据驱动 | Gherkin 骨架与 match 断言线索吸收进 API 协作语义层；不执行 DSL、不依赖 JVM、不做真实用例执行 |

> 接口安全测试

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| [Strix](https://github.com/usestrix/strix) | 开源 AI 自主渗透测试（侦察/利用/验证多智能体、PoC 验证后才算发现） | 高（接 LLM + 沙箱） | 自动化红队与真实漏洞验证 | 分阶段渗透计划、证据充分性体检（可复核/需补证）被吸收进安全语义层；不启动智能体、不执行利用动作，不替代人工越权测试 |
| [Astra](https://github.com/flipkart-incubator/Astra) | 自动化 REST API 安全测试（Postman/Swagger 集合、登录登出自动检测、CI/CD） | 高（Mongo + Celery + RabbitMQ） | 开发流程内 API 漏洞扫描 | 认证流覆盖检查与严重级别 CI 门禁被吸收进安全语义层；不接消息队列、不做主动注入/爆破 |
| [VulnAPI](https://github.com/cerberauth/vulnapi) | API DAST（discover 侦察、curl/OpenAPI 扫描、CVSS/OWASP 报告、配置文件引用密钥） | 中（Go 二进制） | 授权 API 的漏洞发现与报告 | discover 攻击面清单、CVSS 风格风险分级、env/file/command/oauth2 密钥引用纪律被吸收进安全语义层；不发请求、非官方 CVSS、不做真实扫描 |

> 本工具

| 项目 | 它是什么 | 上手成本 | 最适合 | 与 QA Toolkit 的关系 |
| --- | --- | --- | --- | --- |
| **QA Toolkit** | 测试工程师的本地工具箱 | 低（pip / Docker） | 个人或小团队产出完整交付物 | — |

**怎么选**：

- 只是日常调试接口 → Hoppscotch / Postman 这类客户端更顺手
- 已有测试框架、只要一份漂亮可分享的报告 → Allure Report 接上适配器就是
- 团队多人协作、要平台化的用例库 / 评审 / 缺陷流 → MeterSphere 是成熟选择
- 只想要 AI 生成用例初稿 → ai_test_agent 直接可用
- 想要 Postman 的本地开源替代（调接口为主） → Bruno 更对口
- 只想把时间戳说成人话、分清「1 个月」和 30 天、或核对跨年周归属 → 时间处理工具的「语义时间」页直接给答案；需在项目里用日期库再选 dayjs / date-fns，JVM 项目用 Joda-Time（新项目优先 java.time）
- 要核对图片属性、比对两张截图差了多少、或挑一个够用的压缩档位 → 图片处理工具的「图片体检」直接给报告；要 AI 超分放大请选 Upscayl（需 GPU），要脚本化批处理选 ImageMagick，要浏览器本地压缩选 Squoosh
- 要按 SLO 判定一次压测是否达标、或先把阶梯加压曲线算清楚 → 接口性能测试「性能语义层」直接出 Pass/Fail 与容量预估；要做 CI 内的脚本化压测选 k6，要高并发用户行为模拟选 Locust，要多协议与录制工程选 JMeter
- 要先确认 OpenAPI 文档能不能被渲染、给接口排多语言示例、把 mock 依赖编成场景、或起一份 BDD 骨架再补断言 → 接口研发辅助「API 协作语义层」直接出本地清单；看文档与试调用请选 Swagger UI，要现代文档 + 多语言示例选 Scalar，要网络层 mock 复用同一份 handler 选 MSW，要真正跑 BDD/性能一体化选 Karate
- 要为授权 API 做上线前安全自查、列攻击面清单、按严重级别设 CI 门禁、或核对话单密钥有没有写明文 → 接口安全测试「安全语义层」直接出本地清单与 Pass/Fail；要 AI 自主渗透验证请选 Strix，要集合驱动的全量 API 漏洞扫描选 Astra，要 CVSS/OWASP 报告的 DAST 选 VulnAPI
- 要算网段、从一大段日志里揪出所有 IP、或并列比对两个数据源的归属地 → IP 查询工具「IP 语义层」直接出本地结果；要完整的 IP 卡、泄漏检测与全球探针请选 MyIP（需自托管），要离线批量归属库选 ip2region，要真正联网查 WHOIS 选 weppos/whois
- 需要团队级 Web/移动 BDD 平台、可视化 AI 步骤 → Cometa 更对口（前提是能扛 Docker/K8s 部署）
- 要写 Web UI 的端到端测试 → Playwright / Cypress 才是正解（我们不碰浏览器引擎，只借鉴它们的确定性机制）
- 程序里批量造假数据 → Faker 直接当库用最顺手；要「不重复 / 按比例留空 / 按规则过滤」再回到数据生成工具
- 造完数据还想知道这批质量如何 → SDV 会给 0–100 分但需 ML 建模；这里给的是零依赖的轻量体检
- 构造 LLM 偏好数据集 / 评测集 → distilabel、easy-dataset 更对口；这里只做评测集格式导出这一环
- 要录制真实流量并自动 mock 依赖 → Keploy 更对口；这里只导入 HAR，用声明式噪声字段让回放稳定
- 要给 Go 函数批量生成表驱动测试骨架 → gotests 更对口；这里借鉴的是模板参数机制，不生成 Go 代码
- 想让覆盖率驱动单测补齐 → qodo-cover 是思路参考（已停维且 AGPL）；这里只做静态质量体检与尝试留痕
- 要团队级研发健康度持续监测（Cycle Time / MTTR 等）→ DevPulse 更对口；这里只借结果型健康分与四档分层，不做数据采集器
- 要 Coverity 静态扫描的离线报表与跨季度趋势 → coverity_metrics 更对口；这里借的是 ZIP 反向渲染与匿名化交付
- 要团队缺陷全流程管理（工作流 / 权限 / 自定义字段）→ MantisBT 是成熟选择；这里只借配置分层与安全升级纪律
- 单机翻日志、想按时间或级别快速定位 → lnav 更顺手；这里借的是格式识别与直方图，方便在测试流程里直接出统计表
- 要团队级日志采集、流式查询与集中告警 → Graylog / Loki 才是完整方案；这里只做本地文件的条件预设、标签分面与阈值提示
- 要团队自助 BI、SQL Lab 与模型管理 → Superset / Metabase 更对口；这里只做单数据集的过滤联动、计算指标与字段画像
- 以 SQL 查询为中心、要参数化报表与定时推送 → Redash 更合适；这里只在已导入数据上做指标阈值提示
- 在终端里看 Git diff、要主题与 n/N 跳转 → delta 更顺手；这里借的是并排行号、词级高亮和差异组导航
- 要看重构后的语法结构变化 → difftastic 覆盖 30+ 语言；这里只对 JSON 做轻量结构对比，解析失败就回退行级 diff
- 要比整个目录的文件清单并做合并 → WinMerge 更完整；这里只做 ZIP 内文本文件清单对比，带体积与路径安全上限
- 要给英文内容算可读性年级 → Text-Statistics 的年级公式更全；这里只做 Flesch / FK / Gunning Fog 三项与规则音节估算，中文/日文会明确回退
- 要按平台精算文案字数或做主题切换 → text-count 这类网页更贴合；这里只做假名分列、三档阅读时长与六个渠道的本地粗算，不替平台承诺
- 模型返回了带注释、单引号或截断的 JSON，想看清它到底改了什么 → json_repair 这类库更专业；这里只做有界启发式修复并逐条列出动作，人工复核不可省
- 只想快速看结构、搜字段和统计 → json-formatter 这类网页更轻；这里把统计、树视图与搜索塞进解析结果，数据仍不出本机
- 要在桌面端做格式化、对比、JSONPath 三合一 → JSONify 更完整；这里借它的对比选项、差异筛选和实时查询，不做原生应用与历史记录
- 要在浏览器里拖操作、设断点、分享配方 URL → CyberChef 更完整；这里只借 Auto Bake、操作搜索与分步中间结果，输入始终留在本机
- 要在命令行里自动爆破 hash 或跑 Brainfuck → Ciphey 更对口；这里只做受限深度的编码链自动识别和人工复核
- 要创建/挂载真正的加密卷、隐藏卷 → VeraCrypt 才是对的工具；这里只借密钥文件与 PIM 思路做本地 KDF 参数演练
- 需要「需求 → 用例 → 执行 → 报告 → 签字」一条龙、数据不出本机 → 这种场景才轮到 QA Toolkit

这些项目里好的设计我们尽量吸收（取舍记录在 `DESIGN.md`），但边界也清楚：QA Toolkit 不做多租户、不做托管 Mock、不做重型脚本引擎——单机工具的确定性和低门槛优先。

</details>

## 架构概览

**这些事情已经处理好：**

| 难题 | QA Toolkit 怎么做 |
| --- | --- |
| 工具多、入口散 | 统一的页面路由和配置中心，侧边栏一处切换，每个工具页自带文档 |
| 结果可信度没法判断 | 运行记录携产物指纹，验收工作流先机器检查、再人工签字 |
| 多语言维护成本高 | 词库按「中文原文 → 译文」维护，未覆盖的文案自动回退原文 |
| 首屏加载慢 | 图片按显示尺寸缩放并缓存、CSS 压缩、常驻脚本合并成单个组件 |
| 云端应用会休眠 | 定时任务每 6 小时用真实浏览器唤醒，兼容休眠确认按钮 |
| 密钥散落在代码里 | 敏感配置统一走 Streamlit Secrets，模板入库、真实值不入库 |
| 提示词要反复调 | 提示词放 YAML，改配置即生效、不发包不重启；关键设计取舍见 [DESIGN.md](DESIGN.md) |
| 绩效结果好不好、比上轮差在哪 | 缺陷绩效健康分（0–100 + 四档分层）+ 基线快照对比；只有一轮数据时不臆测趋势 |
| 报告交付外部怕泄密、对方又没原始目录 | `--anonymize` 把用例名/ID 换稳定别名（映射单独存），归档 zip 用 `report-from-zip` 直接反向渲染成离线 HTML |
| CI 里不想起整套界面 | 独立 `cli.py` 命令行入口复用同一套执行内核，一条命令跑集合并产出 JUnit / 报告，不引入第二套引擎 |
| 外部同事没装任何环境也要看报告 | 报告查看器用零依赖 TypeScript 构建成单文件 HTML 随包发布，浏览器直接打开，用户无需装 Node 或 Python |
| 配置改了怕升级被覆盖 | 分层配置（内置默认 + 用户覆盖），写入前自动备份、权限收紧 |
| 对标能力越加越厚怕塞进页面 | 语义计算收进 `utils/*_parity.py` 纯函数，页面只保留 tab 与按钮的薄接入；日志扫描与 WHOIS 解析都有明确上限 |

```mermaid
flowchart TB
  subgraph Entry[入口]
    A[streamlit_app.py 界面入口]
    A2[cli.py 命令行入口]
  end
  subgraph UI[界面层]
    B[工具页面 ui/pages]
    C[通用组件 ui/components]
    D[i18n 四语言词库]
  end
  subgraph Core[能力层]
    E[工具核心 tools]
    F[接口自动化/性能/安全]
    G[验收与审计 core]
    R[报告渲染 reporting]
    S[本地语义层 utils/*_parity.py]
  end
  subgraph Viewer[离线报告查看器]
    V1[web/report-viewer TypeScript 源码]
    V2[随包发布的 report_viewer.html]
  end
  subgraph Out[产物层]
    H[CSV/Excel/JSON/报告]
    I[workspace 运行记录]
  end
  A --> B --> E --> H
  A --> C
  C --> S --> H
  A2 --> F
  A2 --> R
  D --> B
  D --> C
  F --> H
  R --> V1 --> V2 --> H
  E --> G --> I
  H --> I
```

> 报告查看器是零 npm 依赖的 TypeScript 渲染层（`web/report-viewer/`），用 Node 内置的类型剥离能力构建，产物 `report_viewer.html` 随 Python 包发布，Python 侧只做数据内联，用户无需安装 Node。详见 [架构审视](docs/architecture-review.zh-CN.md)。

<details>
<summary>使用边界</summary>

- **安全测试是基线自查工具，不是攻击平台**：只对已授权目标使用，别直接对着生产环境跑；自动化扫描替代不了人工安全测试。
- **AI 生成的用例是初稿**：业务规则和边界条件还要自己过一遍。
- **Streamlit 里压测别一上来就开大并发**：先用小规模确认脚本和断言正常，再放大线程数。
- **Cloud 上的产物是临时的**：`workspace/` 不长期保存，跑完及时下载。

</details>

## 数据在哪里？

一句话：**默认全在你自己的机器上，这个应用没有后台服务器，也不会把你的文件传走。**

- **本地运行**：所有工具在你自己的机器上执行，`workspace/` 里保存上传文件、报告和任务运行记录。不登录、不联网也能用绝大多数工具。
- **AI 模型**：配了 Key 才会把提示词发给你选的模型服务商（通义千问 / 文心一言 / 讯飞星火 / 智谱 ChatGLM）；没配 Key 就不走这一步。发给模型的内容对你选的服务商可见，介意的话别把敏感数据放进用例文本。
- **云端体验版**：部署在 Streamlit Community Cloud，实例是临时的，`workspace/` 不做长期保存，不要上传敏感数据。跑完记得下载产物。
- **Secrets**：`.streamlit/secrets.toml` 只在本机或 Cloud 后台保存，已在 `.gitignore` 里，不会误提交。仓库里只有 `.streamlit/secrets.toml.example` 模板。
- **保活任务**：定时任务只访问应用自己的 URL 等待页面渲染，不上传数据。

**遥测与更新**：这个开源版本**没有埋点、没有崩溃上报、没有分析收集**。本地运行时，除了你主动调用的 AI 模型接口，应用不会向外发起数据流。云端体验版由 Streamlit Cloud 托管，其平台层面的运行记录遵循 Streamlit 自己的数据政策；应用的更新通过仓库 Release 手动获取，没有后台自动更新通道。

| 你的操作 | 数据去哪 |
| --- | --- |
| 用数据生成 / 正则 / JSON / 日志等本地工具 | 只在本机内存和 `workspace/`，不出网 |
| 用 AI 生成用例（已配 Key） | 提示词发给你选的模型服务商 |
| 跑接口自动化 / 性能 / 安全测试 | 请求发到你填写的目标地址 |
| 云端体验版上传文件 | Streamlit Cloud 的临时实例，不长期留存 |
| 下载报告 / 产物 | 直接落到你自己的浏览器 |

## 常见问题

<details>
<summary><b>一个人用，会不会太重？</b></summary>

不会。一条命令就能在本机跑起来，没有账号体系、没有团队配置。用到验收签字时再开「运行记录」，不用也能正常出结果。

</details>

<details>
<summary><b>界面语言怎么切？会不会重置？</b></summary>

侧边栏最上面的「界面语言」下拉框随时切换，不用重启（侧栏默认收起，点左上角的 `»` 展开）。切换后 URL 带上 `?lang=en-US` 这样的参数，并记在浏览器本地；也可以直接把带参数的链接分享给别人。没带参数时按浏览器语言自动定位（含 `Accept-Language` 权重解析），识别不了就用简体中文。优先级是：手动选择 > 浏览器记住的偏好 > 自动定位 > 默认简体中文。

</details>

<details>
<summary><b>没有 API Key 能用吗？</b></summary>

能。除了测试用例生成器等 AI 相关功能，其余工具都不需要 Key。想试 AI 功能可以在 secrets 里配一个示范 Key，页面上的「免费体验示范」入口就能用。

</details>

<details>
<summary><b>手机上能用吗？</b></summary>

界面做了移动端适配，能看结果和下载文件。但上传大文件、跑压测这类操作还是建议用桌面浏览器。

</details>

<details>
<summary><b>项目在持续维护吗？</b></summary>

在维护。最近刚做了首访语言定位修复、首屏组件树瘦身、云端定时保活和工具卡片连续切换修复。想加工具或语言，按下面的方式提 PR 或 Issue 即可。

</details>

## 路线图

按版本倒序排列，仅当前最新版本默认展开，更早版本与后续计划折叠在下方。每个版本标注发布日期。

### v1.7.9 · 2026-12-28

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 依赖维护：升级 plotly 7.3.0、openai 3.76.1；python-dateutil 与 reportlab 因与 holidays / streamlit 版本锁冲突保持锁定（#646） |
| ✅ 已完成 | 全量 1417 条用例通过，CI 5/5 全绿 |

<details>
<summary>展开查看更早版本与后续计划（v1.7.8 → v1.0.0，共 19 个版本）</summary>

### v1.7.8 · 2026-12-23

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 依赖维护：升级 PyYAML 6.0.5（含 CVE-2026-142207 修复）、faker 40.83.0、pycryptodome 4.8.0、urllib3 2.8.1、openai 3.72.0；reportlab 与 python-dateutil 因与 streamlit / holidays 锁冲突保持锁定（#644） |
| ✅ 已完成 | 全量 1417 条用例通过，CI 5/5 全绿 |

### v1.7.7 · 2026-12-17

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标性能工程实践：接口文本对比 token 级 diff 增加大文本采样保护，长文本场景约 10x 加速，补对应单测（#641） |
| ✅ 已完成 | 按当前 UI 重制全部 19 张静态截图与 20 条演示动图（#640），文档演示素材与界面同步 |
| ✅ 已完成 | 依赖维护：cryptography 升至 51.0.1 安全补丁；reportlab / python-dateutil / openai 因与现有版本锁冲突保持锁定（#642） |
| ✅ 已完成 | 全量 1417 条用例通过，测试数口径与 News / 路线图 / 安全与贡献文档同步 |

### v1.7.6 · 2026-12-13

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 Strix / Astra / VulnAPI：接口安全测试新增「安全语义层」（攻击面发现 / CVSS 风格风险分级 / 认证流覆盖 / 证据体检 / CI 门禁 / 密钥引用审计），31 条单测 + 6 条 AppTest 页测 + 1 个 E2E 文件（#637） |
| ✅ 已完成 | 对标 Swagger UI / Scalar / MSW / Karate：接口研发辅助新增「API 协作语义层」（规范体检 / 示例语言 / Mock 场景 / Karate 骨架），32 条单测 + 7 条 AppTest 页测 + 1 个 E2E 文件（#638） |
| ✅ 已完成 | 中英演示文档补上三张语义层面板截图，并补演示小节顺序与跨章节同步回归锁；全量 1415 条用例通过，测试数口径与 News / 路线图 / 安全与贡献文档同步 |

### v1.7.5 · 2026-12-08

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 MyIP / ip2region / weppos/whois：IP 工具新增「IP 语义层」（子网计算 + EUI-64、有界日志提取 IP、五字段归属并列对照、WHOIS 对象分类与文本解析），17 条新单测 + 1 个 E2E 文件（#632） |
| ✅ 已完成 | 对标 k6 / Locust / Apache JMeter：性能测试页新增「性能语义层」（负载计划 / 阈值门禁 / 报告体检 / 配置估算），21 条新单测 + 1 个 E2E 文件（#634） |
| ✅ 已完成 | 合入前把用户输入正则改为手写字符扫描，消除 CodeQL 多项式回溯告警；全量 1329 条用例通过，测试数口径与 News / 路线图 / 安全与贡献文档同步 |

### v1.7.4 · 2026-12-08

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 dayjs / Joda-Time / date-fns：时间工具新增「语义时间」（相对时间、日历期与精确时长、严格解析、区间语义、ISO 周历与高级格式 token），32 条新单测 + 1 个 E2E 文件（#627，随 #628 合入） |
| ✅ 已完成 | 对标 Upscayl / ImageMagick / Squoosh：图片工具新增「图片体检」（属性报告、差异对比、质量阶梯、放大增强），16 条新单测 + 1 个 E2E 文件（#628） |
| ✅ 已完成 | 合并后全局文档检查：补齐能力表、工具表、中英演示文档三处漏登记，新增 6 条回归锁并负向验证；路线图状态对齐合入事实（#629 / #630） |
| ✅ 已完成 | 全量 1280 条用例通过，测试数口径与 News / 路线图 / 安全与贡献文档同步 |

### v1.7.3 · 2026-12-07

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 补齐发布：v1.7.2 的 tag 早于 #620 / #621 合并，本次把加密工具（CyberChef / Ciphey / VeraCrypt）与 JSON 工具（json_repair / json-formatter / JSONify）正式纳入发布版本 |
| ✅ 已完成 | 依赖升级（#623）、CI 组件升级（#622）、README 全局一致性检查（#625）：对照表折叠标签修复、数量口径与四语说明同步 |
| ✅ 已完成 | 首页展示优化：对照表只常驻最近 5 个项目、完整表与「怎么选」默认收起；路线图只展开当前最新版，其余版本与后续计划折叠；架构概览补齐独立 CLI 与 TypeScript 报告渲染层 |
| ✅ 已完成 | 发布口径修正：News 与路线图统一指向 v1.7.3，如实标注 v1.7.2 的发布范围 |

### v1.7.2 · 2026-12-06

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 delta：差异组上一组/下一组导航、并排行号与上下文、行内词级高亮、语法高亮选择 |
| ✅ 已完成 | 对标 difftastic：JSON 按路径结构差异、对象键顺序忽略、解析失败/超预算回退行级 diff |
| ✅ 已完成 | 对标 WinMerge：ZIP 文件对比与文件清单、glob 过滤、路径与解压体积安全上限 |
| ✅ 已完成 | 全局文档同步：中英 README 对标表/怎么选/能力表/路线图、DESIGN、MANUAL、演示与贡献/安全文档 |
| ✅ 已完成 | 对标 Text-Statistics：Flesch / FK 年级 / Gunning Fog 英文可读性评分与音节规则估算 |
| ✅ 已完成 | 对标 text-count：平假名/片假名分列、朗读/常规/快速三档时长、六个社交渠道字数检查 |
| ✅ 已完成 | 对标 RegExr / grex / regex-tester-with-explainer：正则逐 token 大白话详解、悬停看详情、语法速查、重复子串量化 |
| ✅ 已完成 | 对标 json_repair：严格快路径 + 有界容错修复（注释/单引号/尾逗号/截断括号），修复动作逐条列出 |
| ✅ 已完成 | 对标 json-formatter：结构统计、树形视图、子串搜索、本地 UTF-8 文件上传与缩进选项 |
| ✅ 已完成 | 对标 JSONify：忽略空格/大小写/数组顺序、仅比较结构、差异统计筛选与 JSONPath 实时查询 |
| ✅ 已完成 | JSON 工具专项回归：10 条新单测 + 1 个 E2E 文件，全量 pytest 1220 通过 |
| ✅ 已完成 | 字数统计专项回归：14 条新单测 + 1 个 E2E 文件，全量 pytest 1184 通过 |
| ✅ 已完成 | 对标 CyberChef：Auto Bake 自动运行、操作搜索、配方流水线与每一步中间结果，输入留在本机 |
| ✅ 已完成 | 对标 Ciphey：有限深度自动解码链、明文可信度评分与线索子串约束，结果强制人工复核 |
| ✅ 已完成 | 对标 VeraCrypt：PBKDF2 的密钥文件认证因子与 PIM 换算迭代次数（不兼容容器格式） |
| ✅ 已完成 | 加密工具专项回归：新单测 + E2E 覆盖自动解码、配方、Auto Bake 与 PIM 切换，文档四语同步 |
| ✅ 已完成 | 依赖升级（#623）：cryptography 51 / Faker 40.69 / pycryptodome 4.7 / OpenAI 3.63；reportlab 锁 4.5.1（5.x 要 pillow≥13，与 Streamlit 的 pillow<13 冲突）、python-dateutil 锁 2.9（3.x 与 holidays 无兼容组合），pip 解析与全量测试通过 |

### v1.7.1 · 2026-12-05

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 lnav / Graylog / Loki：日志格式识别、gzip/zip 导入、级别分布直方图、标签分面、条件预设与阈值告警（#613） |
| ✅ 已完成 | 对标 Superset / Metabase / Redash：BI 全局过滤联动、AST 白名单计算指标、图表预设与多卡片仪表盘、字段 X-Ray、指标告警 |
| ✅ 已完成 | 全局文档同步：中英 README 对标表 / 怎么选 / 能力表 / 路线图、DESIGN、MANUAL、中英演示与贡献/安全文档 |

### v1.7.0 · 2026-12-04

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | UI 工程判断 6 项改进：响应式三级断点、无障碍焦点环与 skip link、`html lang` 随语言同步、禅道适配器 core-only 解耦、反馈文案诚实化、版本面板与单一版本来源 |
| ✅ 已完成 | 内核整理三项：生成脚本运行时外置为真实模块、跨页 `session_state` typed store 门面、可取消/流式的子进程执行句柄 |
| ✅ 已完成 | 依赖升级：Streamlit 1.65 / pandas 2.3 / NumPy 2.2 / Plotly 7（#603） |

### v1.6.0 · 2026-12-04

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 DevPulse：缺陷绩效结果型健康分（0–100 + 四档分层 + 基线偏移护栏） |
| ✅ 已完成 | 对标 coverity_metrics：报告 ZIP 反向渲染、匿名化稳定映射、大表格上限 |
| ✅ 已完成 | 对标 MantisBT：分层配置（内置默认 + 用户覆盖）、写入前备份 |

### v1.5.3 · 2026-12-03

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 Keploy：HAR / 接口回放噪声字段（动态值只校验存在，CLI/UI/产物三处贯通） |
| ✅ 已完成 | 对标 gotests：用例生成模板参数（JSON 附加约束）+ 提示词占位符与回归锁 |
| ✅ 已完成 | 对标 qodo-cover：生成质量体检（重复/缺字段/分布/评分）+ 失败尝试 JSON 留痕 |

### v1.5.2 · 2026-12-03

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 Faker：造数据三件套修饰符 unique / optional / valid（8 种规则全放开） |
| ✅ 已完成 | 对标 SDV：造完数据质量体检（唯一性/空值率/分布）+ 字段模板与主键约束 |
| ✅ 已完成 | 对标 distilabel：LLM 评测集导出 JSONL / Alpaca / ShareGPT |
| ✅ 已完成 | 对标 audiocraft / easy-dataset：复杂工具独立深度文档 + README 徽章墙 / News / 案例墙 |

### v1.5.1 · 2026-12-03

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 全工具演示动图（20 个）+ 中英演示文档 + 侧栏默认收起 |

### v1.5.0 · 2026-12-02

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 仓库 SEO：Description 与 Topics 按搜索意图优化 |
| ✅ 已完成 | 安全基线与容器多阶段构建（CLI / UI 双镜像）、CodeQL triage |
| ✅ 已完成 | 依赖版本回归锁语义修复：安全下限与当前版本分开 |
| ✅ 已完成 | 依赖分层（删 13 个零引用包）、`pyproject.toml` + `qa-toolkit` 命令、CI 全量 pytest、CodeQL 双语言矩阵 |

### v1.4.0 · 2026-12-02

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | TypeScript 交互式报告查看器（单文件离线）、`report-viewer` 子命令、架构审视与语言选型判断 |

### v1.3.0 · 2026-12-02

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 Allure：失败归类、历史趋势与回归/Flaky 标记、链接模板、失败附件 |
| ✅ 已完成 | 对标 Bruno：JSON Schema 契约断言、集合目录 YAML 导出、CSV 数据驱动、CLI |
| ✅ 已完成 | 对标 Cometa：jq 统一查询、用例级控制、随机数据入变量、响应快照、webhook 通知、敏感变量加密 |
| ✅ 已完成 | 对标 Playwright：轮询断言、执行过程留痕、标签筛选、环境矩阵、HAR 回放、报告 zip、xfail |
| ✅ 已完成 | 对标 Cypress：用例级状态隔离、断言级可重试、请求级断言、响应夹具/stub、认证态自愈、修复建议链接、附件保留策略 |

### v1.2.0 · 2026-12-02

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 hoppscotch：受限 DSL 变量池、接口集合、JUnit XML、多语言 snippet |
| ✅ 已完成 | 对标 MeterSphere：结构化断言、三层变量作用域、签字需重验与通过率阈值 |

### v1.1.0 · 2026-12-02

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 对标 ai_test_agent：Prompt 配置化、追踪矩阵、AI Diff、6 种测试方法 |

### v1.0.0 · 2026-12-02

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 17 个工具与四语言界面 |
| ✅ 已完成 | 验收工作流、人工签字与审计留痕 |
| ✅ 已完成 | 首屏性能优化与云端定时保活 |
| ✅ 已完成 | 浏览器端端到端回归框架 |

### 进行中 / 计划中

| 状态 | 事项 |
| --- | --- |
| 🔄 进行中 | 更多工具页的浏览器回归覆盖 |
| 📋 计划中 | 更多语言与工具（欢迎在 Issues 提需求） |

</details>

## 社区

- **问题反馈与功能建议**：[GitHub Issues](https://github.com/LUCAS-LYX025/qa-toolkit/issues)
- **代码与文档**：[Pull Requests](https://github.com/LUCAS-LYX025/qa-toolkit/pulls)
- **在线体验**：[Streamlit Cloud](https://lucas-testtool-online.streamlit.app/)

## 参与贡献

欢迎提交 Issue、文档和代码。开始前请先读 [行为准则](CODE_OF_CONDUCT.md) 和 [贡献指南](CONTRIBUTING.md)（[简体中文](docs/contributing.zh-CN.md)）。

1. Fork 仓库，新建分支，按项目约定提交改动。
2. 跑一遍 `pytest`，确认没有回归。
3. 发起 Pull Request，说明改了什么、怎么验证的。

<details>
<summary>开发者指南</summary>

| 想做什么 | 看这里 |
| --- | --- |
| 跑测试 | `pytest`（1417 条用例）或 `pytest tests/test_data_generator.py -v` |
| 加工具 | 参考 `src/qa_toolkit/ui/pages/` 下的页面模块与 `config/tool_routes.py` |
| 加语言 | `src/qa_toolkit/config/locales/*.json`，按「中文原文 → 译文」补词条 |
| 加验收工作流 | `src/qa_toolkit/core/workflow_registry.py` |
| 浏览器端到端回归 | 维护者本地维护的独立 E2E 工程（35 个用例文件），未随仓库发布；公开贡献者以 `pytest` 全量测试为验收标准，如需 E2E 验证请在 Issue 中说明场景 |
| 完整操作手册 | [MANUAL.md](MANUAL.md) |

</details>

### 贡献者

<a href="https://github.com/LUCAS-LYX025/qa-toolkit/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=LUCAS-LYX025/qa-toolkit" alt="Contributors" />
</a>

## 安全

发现安全问题，请不要在公开 Issue 里披露，按 [SECURITY.md](SECURITY.md) 通过 GitHub 私密漏洞报告提交（[简体中文](docs/security.zh-CN.md)）。安全测试模块的使用边界见上文「使用边界」。每个工具都经过独立审计，修复记录见 [QA_AUDIT_REPORT.md](QA_AUDIT_REPORT.md)。

## 许可与致谢

本项目采用 [MIT License](LICENSE) 发布，可自由使用、修改与商用，只需保留版权声明。行为准则见 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)，贡献指南见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全策略见 [SECURITY.md](SECURITY.md)。

感谢 Streamlit、pandas、Faker、pytest、Pillow 等开源项目，以及通义千问、文心一言、讯飞星火、智谱提供的模型能力。列在这里不代表这些项目为 QA Toolkit 背书。
