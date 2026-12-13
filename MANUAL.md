# QA Toolkit 操作手册

> 17 个测试工程师常用工具，收在一个本地应用里。

---

## 这些活你大概做过

- 联调前临时造数据，手写十几行随机字符串，开发说"这个格式不对"
- 拿到几十页的需求文档，从哪开始写用例要想一会
- 接口文档改了版本，手动 diff 才找得到变化的字段
- 上线前想做安全基线检查，没有现成的下手路径
- 压测报告的数据散在几处，汇总起来花了一下午

QA Toolkit 把上面这些活收进一个本地可运行的工具平台。启动一次，左边选工具，右边填参数，结果直接导出。

---

## 目录

1. [平台定位与快速启动](#1-平台定位与快速启动)
2. [数据生成工具](#2-数据生成工具)
3. [测试用例生成器](#3-测试用例生成器)
4. [接口研发辅助](#4-接口研发辅助)
5. [接口自动化测试](#5-接口自动化测试)
6. [接口性能测试](#6-接口性能测试)
7. [接口安全测试](#7-接口安全测试)
8. [缺陷绩效分析](#8-缺陷绩效分析)
9. [通用效率工具](#9-通用效率工具)
   - [文本对比](#文本对比工具) · [JSON 处理](#json-处理工具) · [正则测试](#正则测试工具) · [日志分析](#日志分析工具)
   - [字数统计](#字数统计工具) · [时间处理](#时间处理工具) · [IP/域名查询](#ip域名查询工具) · [加密/解密](#加密解密工具) · [图片处理](#图片处理工具) · [BI 数据分析](#bi-数据分析工具)
10. [典型工作流](#10-典型工作流)
11. [验收工作流与人工签字](#11-验收工作流与人工签字)

---

## 1. 平台定位与快速启动

### 整体界面

![平台主页](assets/images/screenshots/01_home.png)

> 想看每个工具的界面和完整操作步骤（带动图），见 [界面与功能演示](docs/SCREENSHOTS.zh-CN.md)（[English](docs/SCREENSHOTS.md)）。
>
> 链路较长的工具有独立深度文档：[接口自动化测试](docs/tools/api-automation.zh-CN.md)（[English](docs/tools/api-automation.md)） · [单文件离线报告查看器](docs/tools/report-viewer.zh-CN.md)（[English](docs/tools/report-viewer.md)）。

平台首页以「测试工程师常用工具集」为核心定位，覆盖六大能力域：

| 能力域 | 包含工具 |
|---|---|
| 正则与文本 | 正则测试、文本对比、字数统计 |
| 日志与 JSON | 日志分析、JSON 处理 |
| 接口与分析 | 接口研发辅助、接口自动化、接口性能、接口安全 |
| 统一入口 | 数据生成、测试用例生成、缺陷绩效分析 |
| 工程化提效 | 时间处理、加密/解密、IP/域名、图片处理 |
| 面向测试实战 | BI 数据分析 |

### 快速启动

```bash
# 安装依赖（界面 + 17 个工具页 + CLI + 测试）
python3 -m pip install -r requirements.txt

# 启动平台
python3 -m streamlit run streamlit_app.py
```

浏览器自动打开 `http://localhost:8501`，左侧边栏为工具列表，点击即可切换。

依赖已分层，只跑接口自动化 CLI 时不必装 Streamlit 与数据栈（实测约 74 MB）：

```bash
python3 -m pip install -r requirements-core.txt
python3 -m pip install -e . --no-deps       # 或 pip install .
qa-toolkit --help                           # 等价于 python -m qa_toolkit.cli
```

也可以 `pip install ".[ui]"` 一次性装成包。项目有 `pyproject.toml` 与 `console_scripts` 入口，包内自带查看器 HTML、i18n 词库与 prompt YAML；Dockerfile 用 `pip install --no-deps .` 把包真正装进镜像，非 root 也能直接跑 CLI。

容器镜像分两个构建目标：`--target ui`（默认，Streamlit 界面 + OCR）与 `--target cli`（纯命令行，不装 UI 栈 / OCR / 资产，约 321 MB）。镜像里用 `QA_TOOLKIT_ROOT=/app` 把运行时目录指向可写的 `/app`，需要保存结果时把宿主目录挂到 `/app/workspace`：

```bash
docker build --target cli -t qa-toolkit:cli .
docker run --rm -v "$PWD/workspace:/app/workspace" qa-toolkit:cli run cases.json
```

> **macOS OCR 支持（可选）：**
> ```bash
> brew install tesseract tesseract-lang
> ```

---

## 2. 数据生成工具

### 界面预览

![数据生成工具](assets/images/screenshots/02_data_generator.png)

### 工具定位

联调造数、回归准备、边界值设计这三类场景都能用。输入参数即可生成，结果支持表格预览和 CSV/JSON 下载，不用写代码。

### 四大功能详解

#### Faker 高级生成器

生成有「真实感」的结构化数据，而不是随机乱码。

**支持的数据类型：**

| 类别 | 可生成字段 |
|---|---|
| 个人信息 | 中文姓名、手机号、邮箱、身份证号、性别、年龄 |
| 地址信息 | 省市区、详细地址、邮编、经纬度 |
| 公司信息 | 公司名、职位、部门、统一信用代码 |
| 网络信息 | IPv4/IPv6、MAC 地址、URL、域名、User-Agent |
| 日期时间 | 日期、时间戳、时间区间内随机日期 |
| 文本内容 | 中文段落、句子、词语 |

**使用流程：**
1. 选择数据类别（如「个人信息」）
2. 勾选需要的具体字段
3. 设置生成条数（支持批次标识和随机种子）
4. 点击生成，预览表格后下载 CSV 或 JSON

**造数据修饰符（借鉴 Faker，可叠加）：**

| 修饰符 | 作用 | 典型用法 |
| --- | --- | --- |
| 值不重复 | 同一批里不出现重复值，候选耗尽会明确报错 | 手机号、邮箱这类要求唯一的字段 |
| 按比例留空 | 按设定比例把值置空（0–0.9） | 模拟真实脏数据，如 20% 用户没填邮箱 |
| 值需满足 | 只保留满足规则的值，共 8 种规则 | `138` 开头手机号、`regex` 匹配、最短/最长长度、纯数字、非空等 |

`valid` 的 8 种规则：以指定文本开头 / 以指定文本结尾 / 包含指定文本 / 正则匹配 / 最短长度 / 最长长度 / 仅为数字 / 非空。正则上限 128 字符（防灾难性回溯），最短/最长长度填整数。实现方式是超采样后过滤——候选耗尽会报错，不会静默少给。

**质量体检（借鉴 SDV 的「生成 → 评估」闭环）**：生成后结果区下方给出综合评分、唯一值占比、空值占比与长度分布，零新增依赖。这批数据能不能直接用，先看这几个数。

> **场景举例：** 注册接口联调，需要 50 条含姓名、手机号、邮箱的用户数据。选「个人信息」类别，勾选三个字段，输入 50，导出 CSV，直接给开发导入。想模拟脏数据就开「20% 留空 + 手机号 138 开头」，生成后看质量体检确认空值率符合预期。

---

#### 基础随机生成器

快速生成单字段值，适合即用即取，无需配置。

| 生成类型 | 说明 |
|---|---|
| 随机字符串 | 可指定长度、字符集（字母/数字/混合/特殊符号） |
| 随机数字 | 指定范围和位数 |
| UUID | 标准 UUID v4 格式 |
| 密码 | 指定长度、复杂度规则 |
| 邮箱 | 支持自定义域名或随机域名 |
| 手机号 | 国内手机号（支持座机、国际区号） |
| 身份证号 | 符合校验规则的虚拟身份证 |
| 地址 | 按省市区生成详细地址 |

> **场景举例：** 测试密码强度校验接口，分别生成：纯数字 8 位、纯字母 8 位、混合 8 位、超长 100 位，各复制一次直接填入请求参数。

---

#### 测试场景造数

按完整业务场景批量生成结构化数据集，适合导入测试和批量接口验证。

**内置场景包含：**
- 注册账号（用户名/手机号/邮箱/密码）
- 员工档案（姓名/工号/部门/职位/入职日期）
- 收货地址（姓名/手机号/省市区/详细地址/是否默认）
- 订单支付（订单号/金额/商品名/支付方式/状态）

**字段模板先行（借鉴 SDV metadata）**：场景结果可对照字段模板做约束校验——字段类型、主键是否重复、必填项、数值范围、正则格式。全部通过会显示「全部 N 条记录通过字段与主键校验」；有问题会逐条列出，是哪条记录的哪个字段违反哪条约束，直接照着改。

**LLM 评测集导出（借鉴 distilabel）**：场景数据除 CSV / JSON 外，还能导出 `JSONL` / `Alpaca` / `ShareGPT`，把每条测试记录当作一组问答，用于 RAG 召回或模型生成数据的评测集。

> **场景举例：** 地址管理模块回归测试，需要 20 条覆盖不同省份的收货地址数据。选「收货地址」场景，设定 20 条，下载 CSV，批量导入系统，直接开始回归。要给 LLM 做评测，改导出 ShareGPT 格式即可。

---

#### 边界值 / 异常值生成器

按字段类型自动推导正常值、边界值和异常值，是测试设计阶段最直接的输入。

**字符串字段示例（规则：长度 1-20，非空）：**

| 类型 | 示例值 | 覆盖意图 |
|---|---|---|
| 正常值 | `hello_world` | 合法输入验证 |
| 最小边界 | `a` | 最短合法值 |
| 最大边界 | `abcdefghij1234567890` | 最长合法值 |
| 超出上界 | `abcdefghij12345678901` | 超长拒绝验证 |
| 空字符串 | `` | 必填校验 |
| 空格 | `   ` | 空白字符处理 |
| SQL 注入 | `' OR 1=1 --` | 注入防护验证 |
| 特殊字符 | `<script>alert(1)</script>` | XSS 防护验证 |
| Unicode | `🎉测试😊` | 编码兼容性 |

> **场景举例：** 用户名字段校验测试，输入字段名和长度规则，工具自动输出全套边界值和异常值，直接用于测试用例设计，省去手动推导。

### 实用技巧

- 批次标识写清楚（如 `qa0410`、`regression_v2`），方便后续追溯是哪批数据
- 回归场景填写**随机种子**，同参数可复现完全相同的一批数据
- 造完数据优先下载文件，不要只复制文本，方便多次复用

---

## 3. 测试用例生成器

### 界面预览

![测试用例生成器](assets/images/screenshots/03_test_case_generator.png)

### 工具定位

把「读需求文档→提取功能点→设计覆盖维度→写用例」这个费时费力的过程，变成「输入需求→模型生成→人工筛选确认」，让初稿生成从几小时缩短到几分钟。

### 核心能力

| 能力 | 说明 |
|---|---|
| 多模型支持 | 通义千问、智谱 GLM、DeepSeek、Kimi、豆包、OpenAI、Claude、Gemini、Grok、Mistral |
| 智能生成 | AI 自动分析需求，生成全面覆盖的测试用例 |
| 6 种测试方法 | 按等价类、边界值、判定表、场景法、错误推测、状态转换组织用例，可按需启停 |
| 图片识别需求 | 上传需求截图、原型图、聊天截图，OCR 提取文字后继续生成 |
| 需求分析助手 | 自动梳理功能点、业务约束、建议覆盖维度和待确认项 |
| 追踪矩阵 | 从需求提取可验证条目，与用例双向映射，算出覆盖率并列出漏测需求 |
| 需求变更 Diff | 对比新旧需求，识别新增/修改/删除条目，标注受影响的用例 |
| 提示词可配置 | 提示词写在 `config/prompts/*.yaml`，改完即生效、不用改代码（见 [提示词配置说明](docs/prompt-configuration.md)） |
| 模板参数（JSON） | 把行业、断言风格等附加约束写成 JSON 注入提示词，不用改 YAML 或代码 |
| 生成质量体检 | 每次生成后给重复、必填字段、分布和 0–100 评分；失败也留 JSON 尝试记录 |
| 灵活导出 | Excel、CSV、Markdown、JSON 格式导出 |
| 历史追溯 | 完整记录生成历史，支持快速重新加载和对比 |

### 完整使用流程

```
Step 1  选择模型
        根据需求复杂度选模型分组：
        免费示范 → 体验演示
        均衡 → 日常迭代用例
        旗舰 → 复杂业务规则
        推理 → 深度边界分析

Step 2  配置 API
        填入所选平台的 API Key（免费示范组无需填写）

Step 3  准备需求（支持三种方式组合使用）
        ① 手动输入：直接粘贴需求文本
        ② 图片 OCR：上传截图自动识别文字
        ③ 结构化补充：填入模块名、业务规则、验收标准、不覆盖范围

Step 4  分析需求
        点击「需求分析助手」，查看：
        - 识别出的功能点列表
        - 提取的业务规则和约束
        - 建议覆盖的测试维度
        - 需要确认的模糊需求项

Step 5  设置选项
        - 目标用例数（建议先设 10-20 条，确认质量后再扩大）
        - 输出语言（中文 / 英文）
        - 测试风格（功能覆盖型 / 边界探索型 / 安全验证型）
        - 覆盖维度（正常流程 / 异常分支 / 边界值 / 权限 / 性能）

Step 6  生成用例
        AI 分析需求并输出结构化用例，包含：
        用例编号、所属模块、用例标题、前置条件、操作步骤、预期结果、优先级

Step 7  筛选导出
        按模块、优先级筛选，导出 Excel/CSV 到测试管理工具

Step 8  追踪与 Diff（结果页第 4 个 tab）
        - 追踪矩阵：看需求条目数、已覆盖/未覆盖、覆盖率，点开映射明细
        - 漏测清单：未覆盖的需求 ID 会单独列出，据此补用例
        - 变更分析：把修改后的需求粘进「变更后的需求文本」，点「分析变更」，
          查看新增/修改/删除/未变条数及受影响的用例
        说明：没配 API Key 时走本地关键词规则 + SequenceMatcher，照样能用；
              配了 Key 会额外做 AI 语义映射，结果更准但非必需
```

### 模板参数与生成质量体检（本轮新增）

模板参数借鉴 gotests 的 `-template_params`，解决的是「每次都要改提示词 YAML」这件事：

1. 在「生成配置」tab 展开「模板参数（JSON，可选）」。
2. 填入 JSON 对象，例如 `{"行业": "电商", "断言风格": "给出可核对的数字"}`。
3. 参数会作为附加约束出现在提示词的 `{template_params_text}` 段落里；键名不能覆盖 `requirement` / `style` 等内置变量，最多 20 项、单值 500 字符，非法输入会直接报错。
4. 参数只在本次生成调用内生效，失败或下次生成都会清空，不会串到别的批次。

生成质量体检借鉴 qodo-cover 的「生成后校验 + 留痕」，但不采集代码覆盖率、不调用模型复跑：

- 看什么：评分（0–100）、唯一用例占比、用例数 / 目标数、重复 ID / 名称、必填字段缺失、优先级与测试类型分布。
- 怎么用：结果 tab 的「生成质量体检」展开后看问题列表；点「下载尝试记录」拿到 `test_case_generation_attempt.json`，含状态、原因、质量指标与用例指纹。
- 失败也会留档：模型额度不足、JSON 解析失败等场景会写 `status=failed`，便于回看是配置问题还是模型问题。

注意：这是**静态体检**，评分高不等于用例一定能发现缺陷；真正执行验证要靠接口自动化、验收签字和人工评审。

### 多模型选择指南

| 分组 | 代表模型 | 最适合场景 |
|---|---|---|
| 免费示范 | 智谱 GLM-4.7-Flash | 第一次试用、演示给他人看 |
| 均衡 | 通义 Qwen-Flash、文心一言 | 日常迭代、大批量生成 |
| 旗舰 | GPT-4o、DeepSeek-V3 | 复杂业务规则、高质量要求 |
| 推理 | o1、DeepSeek-R1 | 深度边界推导、安全规则分析 |

### 需求输入最佳实践

**手动输入模板：**
```
【功能名称】用户新增收货地址

【需求描述】
用户可在 App 端新增收货地址。
新增地址时姓名、手机号、省市区、详细地址为必填项，手机号需校验格式。
一个用户只能有一个默认地址；勾选默认地址时，原默认地址自动取消。
保存成功后返回地址列表页并立即展示最新地址。

【业务规则】
- 手机号格式：11位国内手机号，1开头
- 地址数量上限：每用户最多 20 条

【验收标准】
- 新增成功后地址列表第一条展示新地址
- 手机号格式错误时，保存按钮置灰或给出明确提示

【本次不覆盖】
- 地址编辑和删除功能
- 境外地址
```

> **建议：** 先看需求分析助手的「待确认项」，把不清晰的地方补充说明再生成，质量会明显更高。

---

## 4. 接口研发辅助

### 界面预览

![接口研发辅助](assets/images/screenshots/04_api_dev_tools.png)

### 工具定位

接口文档质量参差不齐：字段缺描述、必填项不明确、版本更新后变化不透明。这个工具帮你在开始测试之前先把文档梳理清楚，并按需生成回归清单、Mock 脚本和调试代码。页面底部还有「API 协作语义层」——借鉴 Swagger UI / Scalar 的规范兼容矩阵、MSW 的 handler 场景编排和 Karate 的 Gherkin + match 断言，只做本地体检与计划。

### API 协作语义层（对标 Swagger UI / Scalar / MSW / Karate）

七个 tab 下方新增四个子区，不发包、不启动服务、不执行用户脚本：

1. **规范体检**：粘贴 OpenAPI / Swagger 文档，识别方言（Swagger 2.0 / OpenAPI 3.0.x / 3.1.x / 3.2.0）与 example / schema 字段线索，判断能否被 Swagger UI 渲染；不是官方 Schema 校验，不解析 `$ref`，「可渲染」不等于文档合法。
2. **示例语言**：按接口列出 cURL / Python requests / JavaScript fetch / Go / Karate 五种示例的覆盖计划与缺失项；真实代码片段仍由「请求代码片段」生成，这里不拼可执行脚本。
3. **Mock 场景**：把接口编成「method + 路径 + 成功/空数据/错误/延迟」的 handler 计划，提示路径参数与重复路由；不启动 Mock 服务、不拦截真实请求，Base URL 只接受 http/https。
4. **Karate 骨架**：为单个接口生成 Given/When/Then 骨架与 match 断言线索，Examples 只做数据驱动提示；不执行 DSL、不依赖 Java 运行时。

> **典型用法：** 拿到一份新文档，先在「规范体检」确认方言与示例字段，再去「示例语言」排要出哪些语言的示例；联调前用「Mock 场景」列出依赖接口的四种响应，最后用「Karate 骨架」起一份 BDD 测试骨架再人工补断言。

### 七大功能详解

#### 文档标准化导出

把来自不同来源的接口定义（Excel/Swagger/Postman/HAR/Bruno/.bru/文本）统一整理成标准 JSON 或 Markdown 格式，消除格式差异，方便后续处理。

**支持导入格式：**
`xlsx` · `xls` · `json` · `har` · `bru` · `txt` · `md` · `yaml` · `yml`

**自动处理内容：**
- 补全缺失的字段描述
- 统一请求方法大小写
- 规范化参数名称和类型
- 整理响应示例格式

---

#### 接口体检

扫描接口文档，输出结构性问题清单，让你在开始测试前就知道哪些地方有隐患。

**检查项包含：**

| 检查项 | 说明 |
|---|---|
| 重复接口 | 相同路径和方法的接口重复定义 |
| 缺少响应示例 | 接口没有任何成功/失败响应示例 |
| 参数缺少描述 | 请求参数没有中文或英文说明 |
| Header 不一致 | 同一文档中认证 Header 命名不统一 |
| 必填参数未标注 | required 字段缺失或不明确 |
| 类型不合法 | 参数类型与示例值不匹配 |

---

#### 接口变更分析

上传两个版本的接口文档，自动对比差异，输出结构化变更报告。

**变更类型识别：**
- 🟢 **新增接口**：新版本中出现的接口
- 🔴 **删除接口**：旧版本存在但新版本移除的接口
- 🟡 **修改接口**：路径相同但参数、响应结构发生变化
  - 新增字段 / 删除字段 / 字段类型变更 / 字段描述变更

> **场景举例：** 版本迭代后，开发说"只改了几个接口"，实际上文档里改了十几个。通过变更分析一键找出所有差异，生成精准的回归范围。

---

#### 回归清单生成

基于接口体检和变更分析的结果，自动生成带优先级的回归接口清单。

**清单内容：**
- 接口名称和路径
- 变更类型标注（新增 / 修改 / 高风险）
- 建议测试优先级（P0/P1/P2）
- 关联的风险点描述
- 建议检查项

---

#### 断言模板生成

根据接口的响应示例，自动生成三种严格级别的断言代码片段。

**三种断言级别：**

```python
# 存在性断言（最宽松）
assert "data" in response.json()
assert "userId" in response.json()["data"]

# 标准断言（推荐）
assert response.status_code == 200
assert response.json()["code"] == 0
assert isinstance(response.json()["data"]["userId"], int)

# 严格断言（最严格）
assert response.status_code == 200
assert response.json() == {
    "code": 0,
    "message": "success",
    "data": {"userId": 12345, "name": "张三"}
}
```

---

#### Mock 服务生成

根据接口定义生成可直接运行的 Python Mock Server 脚本，前端联调时不需要等后端接口就绪。

**生成内容示例：**
```python
from flask import Flask, jsonify
app = Flask(__name__)

@app.route('/user/address', methods=['POST'])
def create_address():
    return jsonify({
        "code": 0,
        "message": "success",
        "data": {"addressId": 1001}
    })

if __name__ == '__main__':
    app.run(port=8080)
```

---

#### 调试代码片段生成

一键生成不同语言的接口调试代码，减少手写重复样板代码的时间。

**支持语言（7 种）：**
- Python（`requests` 库）
- JavaScript（`fetch` / `axios`）
- cURL 命令行
- Node.js（`axios`）
- Go（`net/http`）
- Java（`OkHttp`）
- PHP（cURL）

**Base URL 支持下拉选择：** 页面内可预设多个环境地址（开发/测试/预发/生产），切换环境时代码自动同步更新，不需要手动替换。

---

### 推荐使用顺序

```
情况：接口文档很乱
→ 先「文档标准化」→ 再「接口体检」

情况：准备联调
→ 先「Mock 服务生成」→ 再「调试代码片段生成」

情况：准备版本回归
→ 先「变更分析」→ 再「回归清单生成」

情况：准备接口自动化
→ 先「接口体检」→ 再「断言模板生成」
```

---

## 5. 接口自动化测试

### 界面预览

![接口自动化测试](assets/images/screenshots/05_api_automation.png)

### 工具定位

从接口文档到可执行测试脚本，不用手写代码。导入文档、配置参数、生成脚本、执行、查看 HTML 报告，五步完成接口基础回归。

### 核心组件

| 组件 | 功能 |
|---|---|
| API 请求客户端 | 支持 HTTP/HTTPS，GET / POST / PUT / DELETE / PATCH |
| 测试用例管理 | 基于 pytest/unittest 框架，支持参数化测试 |
| 断言验证机制 | 状态码断言、响应时间断言、响应内容断言 |
| 变量池 + 前后置脚本 | 前置 `set` 写变量、后置 `set` / `expect` 取响应值并断言；请求里的 `{{name}}` 自动替换，打通「登录取 token → 带 token 调接口」依赖链 |
| 结构化断言与提取 | Step 3 用 JSON 配置八种断言来源（status/header/body/time/variable/jq/schema/snapshot）加 script 直写、三种提取（json_path/jq/regex），编译成受限 DSL 执行，界面友好且安全边界不变 |
| 三层变量作用域 | 环境级 < 集合级 < 临时（脚本 `set`）；环境配置可带自己的变量池与前后置脚本，集合级覆盖同名环境级变量 |
| 接口集合 | 预览页「保存接口集合」导出 JSON，下次从 JSON 导入入口重新加载，接口清单可复用 |
| JUnit XML 导出 | 执行结果导出标准 JUnit 报告，CI 系统可直接消费 |
| 失败归类与状态语义 | 失败自动归类（超时/连接/4xx/5xx/脚本/断言…），断言失败=产品缺陷、环境脚本异常=测试缺陷，报告按类分组 |
| 链接模板 | 环境配置 `issue_url_pattern` / `tms_url_pattern`（`{}` 占位符），用例填缺陷/用例单号，报告自动变可点链接 |
| 执行历史与趋势 | 本地 JSONL 记录最近 50 次执行，报告与验收面板显示通过率趋势、回归/修复/Flaky 标记 |
| 失败附件 | 失败用例完整请求/响应落盘为 JSON 附件，报告一键打开 |
| CSV 导出 | 摘要 CSV 与完整明细 CSV（含归类/错误/链接/附件），Excel 可直接深挖 |
| JSON Schema 契约断言 | 结构化断言新增 `schema` 来源：贴 JSON Schema 对响应体做契约校验（Ajv 同级语义，缺失时内置精简校验兜底） |
| 集合目录导出 | 接口集合导出为 ZIP（每接口一个可读 YAML + README 索引），可 diff、可进 Git 评审，YAML/ZIP 均可重新导入 |
| 数据驱动 CSV | 上传 CSV 每行一组变量，整套用例按行迭代执行，结果标注迭代序号 |
| 命令行 CLI | `python -m qa_toolkit.cli run 集合文件 --junit out.xml`，CI 一条命令接入 |
| 共享脚本片段 | 前后置脚本 `include 片段名` 展开共享片段库，跨集合复用 |
| 示例响应与文档 | 接口清单支持 `docs` / `response_example` 字段，报告详情展示「定义+文档+示例」三件套 |
| jq 统一查询 | 断言/提取支持受限 jq 子集（点路径、数组下标、`length`/`keys`/`first` 等管道），编译期与运行期同规则校验 |
| 响应快照回归 | `snapshot` 来源对响应做结构化 diff，`ignore` 按字段名忽略 token/时间戳等动态值 |
| 用例级控制 | 每条用例可选 `enabled` / `continue_on_failure` / `timeout` / `skip_if`，临时禁用与条件跳过不用改集合结构 |
| 随机数据与敏感变量 | DSL 白名单新增 `fake()` / `fake_regex()` / `totp()`；`secret_` + `enc:` 密文注入前解密、报告里遮盖 |
| 执行流控制 | `stop_on_failure`：失败后跳过剩余用例（requests_script 模式） |
| 完成后通知 | 填 webhook 即可把结果摘要 POST 到企微/钉钉/飞书或自定义接收端，发送失败静默 |
| 轮询断言 | 用例级 `poll` 显式开启：条件未满足时按间隔重发请求直到成立/超时；间隔、次数、超时均有上限 |
| 用例级状态隔离 | 默认每例重置变量池与 HTTP 会话，跨例传值需 `carry_over` 显式声明，消除「顺序跑才过」的隐式依赖 |
| 断言级可重试 | 结构化断言规则可配 `retry`，仅幂等读取型来源可用，失败时重发请求再断言，写操作不重试 |
| 请求级断言与响应夹具 | `assert_requests` 断言实际发出的请求；`fixtures` + `stub` 在路由白名单内用固定夹具响应替代真实请求 |
| 诊断与产物策略 | 失败详情带「修复建议」链接；`bundle-report --trace-policy` 控制只归档失败用例的 trace 附件 |
| 交互式报告查看器 | `report-viewer` 生成单文件 HTML，结果与 trace 内联、离线可用；可按状态/文本/标签筛选，展开看四阶段轨迹 |
| 执行过程留痕 | 每例落 `*_trace.json`，按 setup/request/assertion/teardown 分阶段记录耗时、摘要与断言结果，报告内展开 |
| 标签与环境矩阵 | `tags` 支持 `@tag`；CLI `-g/-G` 按标签或正则筛选，`--envs` 逐环境执行并按环境汇总 |
| HAR 回放 / 报告 zip | `replay` 按录制顺序重放并以响应做基线；`bundle-report` 把 HTML+附件+JUnit+JSON 打成自包含 zip |
| 测试数据管理 | 支持 Excel、JSON 格式接口文档 |
| 快速测试数据 | 内置 JSONPlaceholder 和 ReqRes 公共测试接口 |

### 支持的文档格式

| 格式 | 说明 |
|---|---|
| Excel（.xlsx/.xls） | 包含接口名称、方法、路径、参数等字段的表格 |
| JSON / Apifox / Postman / HAR / Insomnia | 自动检测 JSON 系列格式 |
| Swagger / OpenAPI | 支持 URL 导入或文件上传 |
| 粘贴 Curl | 把浏览器「复制为 cURL」的命令粘进来，解析出方法、URL、Headers、参数与 Body |
| 结构化文本 | 自然语言描述的接口定义 |
| Bruno .bru | Bruno API 客户端格式 |
| 内置示例 | JSONPlaceholder 用户/文章接口、ReqRes 用户接口 |

> 粘贴 Curl 时支持 `-X/--request`、`-H`、`-d/--data`（可多次）、`-G/--get`、`-u/--user`、`-A/--user-agent`、`--json`；`-o`、`--compressed` 等与请求内容无关的参数会被忽略。解析出的 Body 是 JSON 时可直接用于断言和参数化。

### 环境与认证配置

**多环境支持：**
可配置多个环境（开发/测试/预发/生产），切换环境时 Base URL 自动替换，不影响接口定义。

**统一鉴权模式：**

| 认证类型 | 配置方式 |
|---|---|
| Bearer Token | `Authorization: Bearer <token>` |
| API Key | 自定义 Header 名称和值 |
| Basic Auth | 用户名 + 密码（自动 Base64 编码） |
| 自定义 Header | 任意 Header 键值对 |

> **提示：** 鉴权配置一次后对当前文档所有接口生效，不需要逐个接口配置。

### 变量池与前后置脚本

Step 3 的「变量与前后置脚本」折叠区是可选的，用来处理接口之间的依赖。脚本是**受限 DSL**（每行一条指令，不是完整 Python/JavaScript），生成前会做静态校验，非法脚本不会写进产物。

| 指令 | 作用 | 示例 |
|---|---|---|
| `set NAME = 表达式` | 写入变量池，跨用例共享 | `set token = json_path(response_body, "data.token")` |
| `expect 表达式` | 真值断言 | `expect response_text` |
| `expect A == B` | 比较断言，支持 `!=` `>` `<` `>=` `<=` `in` | `expect status == 200` |
| `# 注释` | 注释行 | `# 取登录态` |

可用函数白名单：`json_path(obj, "a.b.0")`、`header("X-Name")`、`env("VAR")`、`now()`、`uuid()`、`random_str(n)`、`len()`、`str()`、`int()`、`bool()`、`regex_extract(text, pattern)`、`coalesce(value, default)`。上下文变量有 `status`、`response_body`、`response_text`、`response_time`（单位秒，后置脚本才读得到响应）。

请求的 path、headers、query、body 里的 `{{name}}` 会在发送前替换成变量池中的值。典型用法：

```
# 后置脚本（登录用例）
set token = json_path(response_body, "data.token")
expect status == 200

# 后续用例的请求头填 Authorization: Bearer {{token}}
```

**边界**：不支持循环、条件分支、自定义函数和属性访问（如 `__class__`），这是有意的安全取舍。变量池的值会写进生成脚本和 `interface_manifest.json`，请勿填长期凭据——凭据仍走上面的鉴权配置脱敏通道。

### 结构化断言与提取（不想写脚本时用这个）

Step 3 的「断言与提取」折叠区接受两个 JSON 数组，点「填入示例规则」可一键生成模板。编译后仍是上面的受限 DSL，所以安全边界完全相同。

**断言规则**字段：

| 字段 | 说明 |
|---|---|
| `source` | `status` / `header` / `body` / `time` / `variable` / `script` |
| `expression` | header 名、JSONPath、变量名，或直接写一条 DSL 断言（`script` 来源） |
| `operator` | `==` `!=` `>=` `<=` `>` `<` `in` `not in` `contains` `exists` |
| `expected` | 期望值；`time` 按**毫秒**填写，运行时自动换算成秒 |
| `description` | 可选，断言失败时更易定位 |

```json
[
  {"source": "status", "operator": "==", "expected": 200, "description": "HTTP 200"},
  {"source": "body", "expression": "code", "operator": "==", "expected": 0},
  {"source": "header", "expression": "Content-Type", "operator": "contains", "expected": "json"},
  {"source": "time", "operator": "<=", "expected": 3000, "description": "3 秒内响应"}
]
```

**提取参数**字段：`name`（变量名）、`source`（`json_path` / `regex`）、`expression`、`default`（可选默认值）。提取结果写入变量池，后续请求可用 `{{name}}` 引用。执行顺序是：环境前置 → 集合前置 → 提取 → 发请求 → 环境后置 → 结构化断言 → 集合后置。

### 回放噪声字段（本轮新增）

HAR 回放最容易假失败的地方是时间戳、随机 ID、traceId 这类每次都变的字段。这里借鉴 Keploy 的 noisy field 思路，但**不抓流量、不自动猜字段**，由你显式声明：

1. 在 Step 3 展开「回放噪声字段（可选）」。
2. 每行写一个点号路径，支持 `*` 通配，例如：
   ```
   data.createdAt
   data.items.*.id
   ```
3. 生成时命中的值会被替换成哨兵，响应比对只要求**字段存在**，不再比较取值。没命中的路径会给出告警，方便发现写错的路径。
4. 配置会写进 `interface_manifest.json` 并纳入产物签名；改了噪声字段就会让旧产物过期，必须重新生成。

CLI 同样支持：

```bash
qa-toolkit replay demo.har --base-url https://dev.example.com \
  --noise-field data.createdAt --noise-field data.items.*.id
qa-toolkit run collection.json --noise-field data.createdAt --junit out.xml
```

注意：噪声字段是「故意少断言」的取舍，不要把业务关键字段放进去。只在确认该字段确实不可控时使用，并在用例说明里写清楚。

### 三层变量作用域

对标 MeterSphere 的环境分层，变量按 **临时（脚本 `set`）> 集合级 > 环境级** 的优先级取值：

- **环境级**：在多环境 JSON 里给每个环境配 `variables` / `pre_script` / `post_script`，切环境时整套生效；
- **集合级**：Step 3「变量池」和前后置脚本，覆盖同名环境级变量；
- **临时**：运行时 `set` 写入，包括结构化提取参数和脚本，优先级最高。

```json
{
  "active_env": "dev",
  "environments": {
    "dev": {
      "base_url": "https://dev.example.com",
      "variables": {"tenant": "dev", "page_size": "20"},
      "pre_script": "set ts = now()",
      "post_script": "expect status == 200"
    }
  }
}
```

环境级脚本同样走 ast 白名单校验，非法语法在生成阶段即拒绝。生成产物的 `interface_manifest.json` 里 `variable_scope` 记录每层来源，便于审计。

### 失败归类与状态语义

对标 Allure 的 Categories 与 failed/broken 语义：

- **状态含义**：`failed` = 断言不过（产品缺陷），`error` = 请求/脚本/环境异常（测试缺陷）。报告里分别标成「失败（产品缺陷）」和「环境/脚本异常」。脚本运行时错误（原被误记为断言失败）已改为归入 `error`。
- **失败自动归类**：按规则 first-match 归入「连接超时 / 连接网络错误 / 目标地址安全校验 / 脚本执行异常 / HTTP 4xx / HTTP 5xx / 断言失败 / 环境异常」等类别，报告的失败详情按类别分组，开头给出「N 类 / M 条」分布摘要。

### 链接模板（缺陷单 / 用例库）

多环境 JSON 顶层（或单个环境内）可配 `issue_url_pattern` / `tms_url_pattern`，`{}` 是单号占位符：

```json
{
  "active_env": "dev",
  "issue_url_pattern": "https://jira.example.org/browse/{}",
  "tms_url_pattern": "https://tms.example.org/case/{}",
  "environments": { "dev": { "base_url": "https://dev.example.com" } }
}
```

接口数据里填 `issue` / `tms`（或 `issue_id` / `tms_id`）字段，执行结果与报告中会自动渲染成可点链接，失败详情里可直接跳转缺陷单。

### 执行历史、趋势与回归标记

每次执行自动追加一行到 `workspace/reports/case_history.jsonl`（保留最近 50 次，纯文件、零数据库）。基于它：

- **趋势**：HTML 报告与验收面板显示近 10 次通过率走势；
- **回归 / 修复**：上次通过本次失败标「回归」，上次失败本次通过标「修复」——签字前优先看回归项；
- **Flaky**：近几次状态来回翻转 ≥2 次标 Flaky（一次失败不算，与 Allure 判定对齐）。

### 失败附件

失败用例会把完整请求头、参数、响应头与响应体落盘为 `workspace/api_cases/attachments/<用例>_attachment.json`（报告里的响应体是截断版，附件是完整版），失败详情里有跳转链接。

### JSON Schema 契约断言

结构化断言的第七类来源 `schema`：把 JSON Schema 填进规则的 `schema` 字段（或 `expression` 里的 JSON 文本），执行时对响应体做契约校验。示例：

```json
[
  {
    "source": "schema",
    "description": "用户契约",
    "schema": {
      "type": "object",
      "required": ["id", "email"],
      "properties": {"id": {"type": "integer"}, "email": {"type": "string"}}
    }
  }
]
```

Schema 本体走 `config.assertion_schemas` 随生成配置下发（不塞进脚本行，避开单行长度上限），校验函数在受限 DSL 白名单里，安全边界不变。运行环境装了 `jsonschema` 时用它做完整校验（支持多 draft），否则用内置精简校验（type/required/properties/enum）。

### 集合目录（Git 友好导出）

接口预览页除「保存接口集合（JSON）」外还有「导出集合目录（YAML，Git 友好）」：ZIP 内含 `README.md` 索引、`collection.yaml` 元数据和 `interfaces/NNN-名称.yaml`（每接口一个可读 YAML）。把 ZIP 解压进仓库即可 diff、评审接口变更；改完的 YAML 或整包 ZIP 都能从「导入接口」重新加载。

### jq 统一查询（断言与提取）

结构化断言和提取参数新增 `jq` 来源，支持点路径、数组下标、`["key"]` 与管道函数（`length` / `keys` / `values` / `type` / `first` / `last` / `tostring` / `tonumber` / `sum` / `min` / `max`）——对标 Cometa 用 jq 统一查询响应、变量与数据库结果的做法。

```json
[
  {"name": "count", "source": "jq", "expression": ".data.items | length"},
  {"source": "jq", "expression": ".data.items[0].name", "operator": "contains", "expected": "alice"}
]
```

第一条是提取（写进 `{{count}}` 变量池），第二条是断言。jq 表达式是**受限子集**：编译期和运行期同规则校验路径段与管道函数，不接受 `__import__` 之类未授权函数，也不执行用户代码。

### 响应快照回归（示例响应做基线）

`response_example` 不只是展示用的示例了——结构化断言新增第八类来源 `snapshot`：把基线填进 `snapshot` 字段（或 `expression` 里的 JSON 文本），运行期做结构化 diff，差异写进断言失败信息。

```json
[
  {"source": "snapshot", "description": "用户详情快照",
   "snapshot": {"code": 0, "data": {"name": "张三"}},
   "ignore": "token,timestamp"}
]
```

`ignore` 是按字段名忽略的动态字段（逗号分隔），比如 token、时间戳、自增 id。基线走 `config.snapshot_store` 下发，不进 DSL 行——和 JSON Schema 一样的处理方式。这是 Cometa 视觉回归三件套在接口场景的等价物。

### 用例级控制与条件跳过

接口清单每条用例可选填以下字段（从 JSON/YAML 集合导入或生成前编辑）：

| 字段 | 作用 |
| --- | --- |
| `enabled: false` | 生成期直接跳过该用例（临时禁用不用删数据） |
| `continue_on_failure: true` | 该用例失败后不阻断后续用例（与全局 `stop_on_failure` 配合：只有非例外失败才阻断） |
| `timeout: 7` | 单用例超时秒数（1-300），覆盖全局 timeout |
| `skip_if: "flag == 'yes'"` | 运行期条件跳过，表达式走同一套受限 DSL 校验；命中后记为 `skipped` |
| `tags: ["@smoke"]` | 用例标签，CLI 用 `-g @smoke` 筛选（也支持正则） |
| `xfail: true` | 预期失败：该用例失败/错误时归为 `skipped` 并在报告标注，不当作回归 |
| `poll: {...}` | 轮询断言（见下），显式配置才启用 |
| `carry_over: ["token"]` | 显式把点名变量传给下一个用例（默认隔离，不继承） |
| `reuse_session: true` | 复用同一个 `requests.Session`（cookie 链场景），默认按用例新建 |
| `assert_requests: [...]` | 请求级断言：验证本次执行确实发出了哪些请求 |
| `stub: {...}` | 路由白名单内用响应夹具替代真实请求，默认关闭 |

`skip_if` 能读到变量池里的变量和白名单函数（比如 `jq_query(response_body, ".code") == 0`），写错表达式在生成阶段就会失败。

**轮询断言**（对标 Playwright web-first assertions）用于「提交后等结果」的异步接口：

```json
{
  "path": "/api/jobs",
  "method": "POST",
  "poll": {
    "expression": "jq_query(response_body, '.status') == 'done'",
    "interval_ms": 500,
    "max_attempts": 10,
    "timeout_ms": 10000
  }
}
```

条件未满足时按间隔重发请求，直到成立、超时或次数用尽；最终断言仍由原有断言链执行，所以轮询成功但断言失败依然会被正确报告。表达式走受限 DSL 校验，间隔 100-5000ms、次数 1-30、超时 1-60s 均会钳制。默认不开启，保持「一次请求一次断言」的确定性。

### 用例级状态隔离与显式传值（对标 Cypress testIsolation）

默认每个用例都从干净上下文开始：变量池重置为「环境 + 集合初始变量」加本用例的 CSV 行变量，`requests.Session` 按用例新建。前置脚本 `set` 出来的 token 不再隐式泄漏给下一条用例——这正是「整批跑才过、单独跑就挂」最常见的来源，而且失败归因会把它误报成产品缺陷。

确实要跨用例传值时显式声明（两个用例都要写 `carry_over`）：

```yaml
# 用例 1：登录
path: /api/login
carry_over: [token]
# 用例 2：带 token 访问
path: /api/orders
carry_over: [token]
reuse_session: true   # 只有确实需要 cookie 链时才开
```

生成配置里 `state_isolation: false` 可以回到旧的全进程共享语义，仅供存量集合迁移期兼容。完整排查配方见 [docs/retry-and-flaky.zh-CN.md](docs/retry-and-flaky.zh-CN.md)。

### 断言级可重试（对标 Cypress retry-ability）

结构化断言规则里加 `retry`，把重试从「整条用例重跑」细化到「某条读取断言」：

```json
{
  "source": "jq",
  "expression": ".data.status",
  "operator": "==",
  "expected": "done",
  "retry": {"max_attempts": 3, "interval_ms": 200}
}
```

只对 `status` / `header` / `body` / `jq` / `time` / `schema` / `snapshot` 这些幂等读取型来源生效；`script` / `variable` 来源在生成期拒绝，写操作（非 GET/HEAD/OPTIONS）只评估一次，避免重复提交订单。次数钳制在 2-10 次、间隔 50-2000ms。和用例级 `poll` 的区别：`poll` 是整条用例按条件轮询，`retry` 是单条断言失败后重发请求再断言，两者建议二选一。

### 请求级断言、响应夹具与 stub

`assert_requests` 用来验「因而非果」——比如下单用例是否真的先查过库存：

```json
{
  "assert_requests": [
    {"method": "GET", "path_glob": "/api/stock/*", "count_min": 1,
     "query": {"warehouse": "WH01"}, "body_jq": ".data | length"}
  ]
}
```

生成时传 `fixtures`（文件名 → 内容），产物会落到 `fixtures/` 子目录；`expected_response` 里写 `{"fixture": "users.json"}` 即可引用响应基线。用例配 `stub` 后，只有命中路由白名单的请求才返回夹具，不发真实请求：

```json
{
  "stub": {"fixture": "users.json", "routes": ["/api/users/*"], "status_code": 200}
}
```

stub 默认关闭、最多 20 条路由、夹具名必须随本次生成提供，避免把真实服务悄悄「屏蔽」掉。这里刻意不做 MITM 拦截：`cy.intercept` 那套代理 + 证书在接口工具箱里风险和体积都远大于收益。

### 认证态自愈、修复建议与附件保留

生成配置 `auth_validate`（受限 DSL 表达式，能读到变量池）配 `auth_retry: 1`：前置脚本跑完后校验登录态，失效自动重跑一次前置脚本，避免 token 过期导致整批用例挂。

报告里每条失败除了归类，还带一条「修复建议」链接，直接指向超时、5xx、断言失败等对应的排障章节。`bundle-report` 新增附件保留策略：

```bash
python -m qa_toolkit.cli bundle-report results.json --trace-policy failed
```

`all`（默认）全保留，`failed` 只保留失败/错误/重试/Flaky 用例的 trace 附件，`none` 不打包附件；HTML、JUnit 与结果 JSON 始终打包。

### 交互式报告查看器（单文件、离线）

报告 zip 里除了静态 HTML，还有一个 `report_viewer.html`——用 TypeScript 写的单文件查看器，CSS、脚本、结果 JSON 与 trace 全部内联，双击即开，不需要服务端和网络。可以按状态筛选、按用例名/路径/标签搜索；展开一条用例能看到断言列表、setup/request/assertion/teardown 四阶段轨迹、失败归类与「修复建议」链接。也可以单独生成：

```bash
python -m qa_toolkit.cli report-viewer results.json --output report_viewer.html --attachments workspace/reports/attachments
```

`--attachments` 可选，指向 `*_trace.json` 所在目录；不传时只展示结果 JSON 里已有的 trace。查看器源码在 `web/report-viewer/`，构建用 `node web/report-viewer/build.mjs`（需要 Node ≥ 22.6，零 npm 依赖）；构建产物已提交进仓库，日常使用完全不需要 Node。旧版静态 HTML 报告仍并行保留。

**大列表与离线回灌**：用例超过 50 条时默认铺前 50 条，工具栏出现「展开全部」按钮；状态筛选和文本搜索仍作用于全部用例，不会被上限截掉。拿到别人归档的 zip、但没当初的结果目录时，可以直接反向渲染：

```bash
python -m qa_toolkit.cli report-from-zip report.zip --output restored_viewer.html
```

`report-from-zip` 只在内存里读 zip 里的 `results.json` 与 trace，带体积/数量护栏；缺 `results.json` 或损坏的 zip 会以退出码 2 报错。

**匿名化交付**：报告要给第三方、又不想暴露用例名/人员名时，给 `bundle-report` 加 `--anonymize`：

```bash
python -m qa_toolkit.cli bundle-report results.json --anonymize --mapping-file archive/mapping.json
```

用例名与 ID 被换成稳定别名 `case_NNN`；同一 `--mapping-file` 跨多次导出复用同一别名，便于对方做趋势对比。mapping 写在 zip 外、权限仅属主可读，绝不进包；匿名包也不打包原始 trace 附件（附件 JSON 里仍含真实用例名）。**注意**：匿名化默认关闭，开启后报告可读性下降，只在对外交付时开启。

### 分层配置（settings）

内置默认随代码升级，用户改动单独放在 `workspace/settings.json`，升级不会被覆盖：

```bash
python -m qa_toolkit.cli settings                      # 查看合并后的配置
python -m qa_toolkit.cli settings --action init        # 生成用户层模板
python -m qa_toolkit.cli settings --action backup      # 备份已有用户层
```

用户层只覆盖已知键，拼错的键会告警并忽略（不会静默生效）；写入走临时文件 + 原子替换，已有配置先备份成带时间戳的 `.bak`，权限收紧到仅属主可读。

### 随机数据与敏感变量

前后置脚本里可以直接造测试数据，复用已有的数据生成器能力：

```
set mail = fake("email")
set name = fake("name", "zh_CN")
set code = fake_regex("[A-Z]{3}[0-9]{4}")
set otp = totp("JBSWY3DPEHPK3PXP")
```

`fake()` 用 Faker（缺失时给最小回退），`fake_regex()` 按正则语法随机生成字符串（不执行正则，分组/断言直接拒绝），`totp()` 是 RFC 6238 一次性口令——对标 Cometa 的随机数据与 MFA 步骤。

**敏感变量**：变量名以 `secret_` 开头且值是 `enc:` 前缀密文时，注入请求前自动解密，报告与失败附件里强制遮盖成 `***`。密钥管理：

```bash
python -m qa_toolkit.cli secret-key                     # 生成 Fernet 密钥
export QA_TOOLKIT_SECRET_KEY="<上一步输出的密钥>"
python -m qa_toolkit.cli encrypt "真实token"             # 输出 enc:... 密文，填进变量池
```

没配置密钥时密文原样注入（不会中断执行，但也解不开），报告里不泄露明文。

### 数据驱动与执行流

- **CSV 迭代**：Step 3 上传数据驱动 CSV（表头即变量名），每行一组变量、整套用例按行展开执行，用例名带「第 N 行」标记，行变量覆盖同名变量池变量（上限 50 行）。
- **stop_on_failure**：勾选后出现失败/错误即跳过剩余用例（仅 requests_script 模式），跳过的用例在报告里标「⏭️ 跳过」。
- **完成后通知**：Step 3 可填 webhook 地址，执行结束 POST 结果摘要（用例数/通过率/前 5 条失败），payload 同时兼容企微、钉钉、飞书机器人与自定义接收端；发送失败静默，不影响结果。CLI 用 `--notify-webhook` 传同一个地址。

### 命令行（CI）

```bash
# 运行集合并输出 JUnit（CI 直接消费）
python -m qa_toolkit.cli run collection.json --junit out.junit.xml

# 指定环境与基础地址
python -m qa_toolkit.cli run collection.yaml --base-url https://dev.example.com --env-config env.json --env dev
```

退出码：全过 0 / 有失败 1 / 参数或环境问题 2。集合支持 JSON、YAML 与集合目录 ZIP。

**按标签筛选**（对标 Playwright `--grep`）：接口清单里填 `tags`（数组或逗号串，支持 `@tag`），命令行按标签或正则挑选用例：

```bash
python -m qa_toolkit.cli run collection.yaml -g @smoke        # 只跑冒烟用例
python -m qa_toolkit.cli run collection.yaml -g "登录"         # 名称/路径正则匹配
python -m qa_toolkit.cli run collection.yaml -G @slow          # 排除慢用例
```

**环境矩阵**（对标 Playwright projects）：同一集合逐环境执行，结果按环境分组汇总：

```bash
python -m qa_toolkit.cli run collection.yaml --env-config env.json --envs dev,staging --junit matrix.xml
```

**HAR 回放**：浏览器导出的 HAR 按录制顺序重放，录制响应作为断言基线（接口清单里的 `expected_response`）：

```bash
python -m qa_toolkit.cli replay captured.har --base-url https://dev.example.com --strict-body
```

**自包含报告**：把 run 的结果 JSON、HTML 报告、附件与 JUnit 打成一个 zip 供 CI 归档：

```bash
python -m qa_toolkit.cli run collection.yaml --json-out results.json --junit out.xml
python -m qa_toolkit.cli bundle-report results.json --output report.zip
# 只归档失败/重试用例的 trace 附件，减少归档体积
python -m qa_toolkit.cli bundle-report results.json --trace-policy failed
# 单独生成交互式查看器（单文件 HTML，离线可用）
python -m qa_toolkit.cli report-viewer results.json --output report_viewer.html
```

**定时执行**：不自建调度器，把 CLI 挂到系统 cron 即可（Cometa 的「调度即 HTTP 调用」在本地工具场景的等价做法）：

```cron
# 每天 09:00 跑一遍回归，JUnit 留给 CI 看板
0 9 * * * cd /path/to/workspace && python -m qa_toolkit.cli run collection.yaml --junit out.junit.xml >> run.log 2>&1
```

也可以直接用 WorkBuddy 的定时任务能力调同一条命令，不需要额外装调度组件。

### 共享脚本片段

在 Step 3「共享脚本片段库」填 JSON（名称 → 脚本文本），前后置脚本里写一行 `include 片段名` 即可展开：

```json
{"login_flow": "set ts = now()\nexpect status == 200"}
```

生成期展开后再过 DSL 校验，跨集合复用同一段逻辑（对标 Bruno 的共享脚本文件）。

### 验收签字与「需重验」

签字时会固化**完整结果指纹 + 验收报告指纹**（SHA-256）。之后如果产物或验收报告发生变化，签字卡会显示「⚠️ 产物已变更，需重新验收」——这是从 MeterSphere「重新提审」借鉴的状态保护。撤销签字会清空指纹，重新验收后才能再次签字。

验收面板还会从运行日志里提取 `total=` / `passed=`，显示**自动化通过率**和可配置的**通过率阈值**（默认 80%）。阈值只提示、不自动拦截签字——最终责任在签字人。

### 运行时依赖说明

自动化测试执行前会检查运行时依赖：
- `requests`、`pandas`、`openpyxl` 是界面侧基础依赖（通常已安装）；CLI 核心只依赖 `requests` + `PyYAML` 等最小集，pandas 已改为按需懒加载
- `pytest` 仅在选择 pytest 模式执行时才检查
- 如有缺失，页面提供一键安装入口（可选择国内镜像源：清华/阿里云/豆瓣/中科大）
- **执行模式必须与生成脚本模式一致**：生成了 pytest 脚本就用 pytest 执行，不能混用

**Excel 文档格式要求：**

| 接口名称 | 请求方法 | 请求路径 | 请求参数 | 期望状态码 | 响应示例 |
|---|---|---|---|---|---|
| 获取用户列表 | GET | /users | page=1&limit=10 | 200 | {"code":0,"data":[...]} |
| 新增用户 | POST | /users | {"name":"张三"} | 201 | {"code":0,"id":1} |

### 完整使用流程

```
Step 1  上传接口文档
        ↓ 支持 Excel / JSON，或直接选「内置快速测试数据」

Step 2  解析预览
        ↓ 系统自动解析出接口列表，逐条查看路径、方法、参数

Step 3  配置测试参数
        ↓ 填入 Base URL（测试环境地址）
        ↓ 配置认证 Header（如 Authorization: Bearer <token>）
        ↓ 选择脚本框架（pytest / unittest）

Step 4  生成测试脚本
        ↓ 点击「生成测试用例代码」
        ↓ 预览生成的脚本内容

Step 5  执行测试
        ↓ 点击「执行自动化测试」
        ↓ 实时查看执行进度和日志

Step 6  查看报告
        ↓ 自动生成 HTML 报告
        ↓ 报告保存到 workspace/reports/
        ↓ 页面内可直接预览，也可下载
        ↓ 失败请求的详情可直接复制为可执行的 curl 命令，粘到终端复现
        ↓ 也可在导出格式里选 .sh，批量导出成 curl 脚本
```

### 生成脚本示例

```python
import pytest
import requests

BASE_URL = "https://api-test.example.com"
HEADERS = {"Authorization": "Bearer <your-token>"}

class TestUserAPI:
    """用户接口自动化测试"""

    def test_get_user_list(self):
        """GET /users - 获取用户列表"""
        response = requests.get(
            f"{BASE_URL}/users",
            params={"page": 1, "limit": 10},
            headers=HEADERS,
            timeout=10
        )
        assert response.status_code == 200
        data = response.json()
        assert data["code"] == 0
        assert isinstance(data["data"], list)

    def test_create_user(self):
        """POST /users - 新增用户"""
        response = requests.post(
            f"{BASE_URL}/users",
            json={"name": "张三", "email": "zhangsan@example.com"},
            headers=HEADERS,
            timeout=10
        )
        assert response.status_code == 201
        assert response.json()["code"] == 0
```

> **建议：** 导入文档前先用「接口研发辅助」做一次体检，能减少残缺文档引发的脚本生成错误。Base URL 填测试环境地址，不要直接打生产。

---

## 6. 接口性能测试

### 界面预览

![接口性能测试](assets/images/screenshots/06_api_performance.png)

### 工具定位

JMeter 风格的接口压测能力，在浏览器里配完参数就能跑，无需单独搭环境。按 JMeter 的思路组织页面：左侧测试计划树、右侧节点配置、底部 Listener 结果区。

### 操作工具栏

界面顶部提供六个核心操作按钮：

| 按钮 | 功能 |
|---|---|
| Test Plan | 查看和编辑测试计划结构 |
| Generate Test Plan | 根据导入的接口文档自动生成测试计划 |
| Start | 启动压测执行 |
| Clear Results | 清空当前测试结果 |
| Reset Config | 重置所有配置到初始状态 |
| Save Test Plan | 保存当前测试计划配置 |

### 压测前状态仪表盘

页面底部实时展示五个关键状态：

| 指标 | 说明 |
|---|---|
| 当前文档 | 是否已导入接口定义 |
| 已选 Sampler | 参与压测的接口数量 |
| CSV 参数化 | 是否启用 CSV 数据源 |
| 事务链路 | 是否配置事务控制器 |
| 运行状态 | 待执行 / 运行中 / 已完成 |

### 推荐使用顺序（三步）

**Step 1：导入接口和配置线程组**
- 在 Test Plan 中导入接口文档
- 确认 Base URL 和参与压测的 Sampler

**Step 2：配置断言、CSV 和事务节点**
- 设置状态码断言和响应时间阈值
- 如需参数化，上传 CSV 并配置字段映射
- 如需链路测试，添加事务控制器

**Step 3：小规模试跑，再放大并发**
- 先跑 1-5 用户冒烟，确认脚本和断言正常
- 逐步扩大并发，在 Listener Dock 查看并导出报表

### 性能语义层（对标 k6 / Locust / JMeter）

测试计划树下方的「性能语义层」有四个子区，只做本地估算与结果解读，不会发起请求：

| 子区 | 做什么 | 怎么用 |
| --- | --- | --- |
| 负载计划 | 按 k6 stages / Locust load shape 的写法描述阶梯加压 | 每行填「时长 目标VU」（如 `30s 10`），点「生成负载计划」，看总时长、峰值 VU 与预估请求；可填方案 B 并列比较 |
| 阈值门禁 | 把 SLO 写成阈值，对上次压测结果逐条判 Pass/Fail | 每行一条 `p95 < 500` / `error_rate < 1%` / `rps > 10`，点「判定阈值」；没有结果时会如实提示 |
| 报告体检 | 把已有结果里的长尾和错误率变成可行动提示 | 跑完压测后点「体检上次结果」，看 P95/均值、最大值/P95 与错误率提醒 |
| 配置估算 | 按线程组参数估并发爬坡与迭代量 | 填并发用户、Ramp-Up、循环、Think Time 与抖动，点「估算配置」；Ramp-Up=0 会提示同时启动的风险 |

注意：`error_rate` 统一按百分比口径，`error_rate < 0.01` 表示 0.01% 而不是 1%。阈值只解析白名单表达式，不执行用户代码。

### 核心配置参数

| 配置项 | 参数 | 建议值（轻量验证） |
|---|---|---|
| 并发用户数（Thread Count） | 同时发送请求的用户数 | 5~20 |
| Ramp-Up 时间（秒） | 所有用户启动完成的时间 | 10~30 |
| 循环次数（Loop Count） | 每用户执行轮次，-1 为无限 | 5~10 |
| 持续时长（Duration） | 测试持续时间，优先于循环次数 | 60~300 秒 |
| 响应超时（秒） | 单次请求最大等待时间 | 10~30 |

### 高级功能

**CSV 参数化**
上传包含账号、Token、订单号的 CSV 文件，让每次请求使用不同的数据，模拟真实用户多账号并发场景。

**事务控制器（Transaction Controller）**
把多个接口组成一条完整链路（如：登录 → 查询商品 → 下单 → 支付），统计整条链路的端到端响应时间，而不只是单个接口。

**断言配置**
- 状态码断言：期望返回 200 / 201
- 响应内容断言：响应体包含 `"code":0`
- 响应时间断言：单次请求不超过 2000ms

**Timer（等待时间）**
- 固定等待：每次请求间固定等待 N 毫秒
- 随机抖动：在区间内随机等待，模拟真实用户行为

### 报告输出

| 格式 | 内容 |
|---|---|
| HTML 报告 | 吞吐量趋势图、响应时间分布、错误率、P50/P90/P95/P99 分位数 |
| JSON 汇总 | 接口级统计数据（平均/最大/最小响应时间、错误率、P95/P99 等分位数） |
| CSV 明细 | 每次请求的原始记录，便于自行分析 |

**分位数口径**：P50/P90/P95/P99 注册在 `api_performance_registry.py`，汇总表格、事务统计、HTML 报告共用一套字段（`p{N}_ms`），避免同一份数据在不同视图里报出不同数值。计算口径可选 `nearest_rank`（JMeter 默认）或 `linear`。分位数适合看长尾延迟——平均值被少数快请求拉低时，P95/P99 更能反映真实的用户体感。

> **重要提示：** 不要一上来就跑大规模并发。先用 5 用户确认脚本和断言正常，再逐步扩大，避免把测试环境打挂。对于长链路场景，优先看事务级统计而不是只看单接口指标。

---

## 7. 接口安全测试

### 界面预览

![接口安全测试](assets/images/screenshots/07_api_security.png)

### 工具定位

统一的应用安全工作台，覆盖 API 文档安全、移动端 APK/IPA/APPX 静态扫描、MobSF 官方集成和 Web 站点基线扫描。定位是授权范围内的低风险探测和清单化审计，不是主动攻击平台。

### 安全边界声明

- 默认聚焦授权环境下的低风险探测、清单化审计和复测导出
- 自动发现结果建议结合人工复核，不把开口接口结果直接当作最终结论
- 移动包静态扫描、MobSF 集成和 Web 基线扫描建议按场景拆开执行

### 四大检查能力

#### API 文档安全基线

导入接口文档，对照 OWASP API Top 10 自动检查：

| 检查项 | 对应 OWASP 风险 |
|---|---|
| 认证机制覆盖率 | API1 对象级权限失效 |
| 敏感字段明文返回 | API3 对象属性级授权失效 |
| 限流和频率控制 | API4 资源和速率限制 |
| 功能级权限控制 | API5 功能级授权失效 |
| 批量分配风险 | API6 批量分配 |
| 错误信息泄露 | API8 安全配置错误 |
| 第三方依赖风险 | API9 库存管理不当 |

**输出产物：**
- Markdown 安全报告（问题清单 + 风险级别 + 修复建议）
- OWASP API Top 10 对照清单
- Nuclei 模板包导出（可直接用于后续自动化验证）
- 权限矩阵（角色 × 接口的访问权限表）
- 基于角色的回归验证清单（按不同角色列出需要验证的接口和权限）
- 风险看板（高/中/低风险问题汇总）
- 安全回归套件（导出可复用的安全测试基线检查单）

**安全语义层（只读已有结果与本地文本）：**

| 子区 | 做什么 | 边界 |
|---|---|---|
| 攻击面发现 | 从接口路径匹配 well-known / 契约文档 / 运维端点等候选，附技术指纹线索 | 只生成「待人工核实」清单，不发请求 |
| 风险分级 | 按严重级别基础分 + 证据/OWASP 线索给发现排序 | 借 CVSS 的 0-10 区间，非官方评分、不替代人工定级 |
| 认证与证据 | 检查 login/logout/refresh/找回/注册/MFA 覆盖；核验证据是否足以复核 | 命中关键词不等于实现正确；「可复核」不代表漏洞真实存在 |
| CI 门禁 | 把「critical 0 条、high 不超过 N 条」写成逐条 Pass/Fail | 只按已有发现计数，不重新扫描 |
| 密钥引用 | 检查配置里 Token/密钥是否为 env/file/command/oauth2 引用 | 明文会标「疑似明文」；不读取引用指向的值 |

> **场景举例：** 接口上线前，导入 Postman Collection，工具自动扫描出 3 个未做认证校验的管理端接口，和 2 处响应体包含用户密码 Hash 的接口，提前在开发修复。再到「安全语义层」可把这些发现按风险分排序、设一条 CI 门禁，再核对配置里的 Token 有没有写明文。

---

#### 移动端静态扫描（APK / IPA / APPX）

上传安装包，本地静态分析，无需真机或模拟器。

**扫描项目：**

| 分析维度 | 具体检查 |
|---|---|
| 硬编码敏感信息 | API Key、内网地址、密码、私钥 |
| 网络安全配置 | 是否允许明文 HTTP、证书校验策略 |
| 证书校验绕过 | SSL Pinning 是否被绕过 |
| 调试标志位 | debuggable 是否为 true |
| 权限声明分析 | 危险权限列表（摄像头、位置、通讯录等） |
| 自定义关键词 | 可自定义关键词扫描（如 xposed、frida、root） |

**输出产物：** Markdown 报告、JSON 结果、CSV 明细

> **场景举例：** App 准备提交应用商店，先跑一次静态扫描，找到调试模式开关未关、硬编码了一个内网 IP 地址、SSL 证书校验被注释掉了三个问题，在提交前修复。

---

#### MobSF 集成（进阶）

接入 MobSF 官方服务，获得更完整的静态/动态分析能力。

**配置方式：**
1. 填入 MobSF 服务地址（如 `http://127.0.0.1:8000`）和 API Key
2. 点击「连通性检查」确认服务可用
3. 上传安装包，触发 MobSF 官方静态分析
4. 一键拉取分析结果，工具整理成测试视角报告

**支持能力：**
- 静态分析：比本地扫描更深入，涵盖反编译后的代码逻辑分析
- 动态报告拉取：拉取已完成的动态分析报告（需 MobSF 侧准备模拟器/真机环境）
- 测试视角二次整理：把 MobSF 的原始报告转化为测试人员可直接使用的问题清单

> **部署说明：** Streamlit Cloud 环境下，MobSF 建议配置为远程服务模式（在 Secrets 中填入 `base_url` 和 `api_key`）。本地 Docker、ADB、Frida 等环境在云端不可用。

---

#### Web 站点基线扫描

对 Web 入口做头部安全和暴露面的轻量检查。

**检查项：**

| 类别 | 具体项目 |
|---|---|
| HTTP 安全响应头 | Content-Security-Policy、X-Frame-Options、HSTS、X-Content-Type-Options |
| TLS 配置 | 协议版本、密码套件、证书有效期 |
| 暴露面检查 | 常见管理后台路径（/admin、/swagger-ui、/actuator） |
| Cookie 安全 | Secure、HttpOnly、SameSite 属性 |
| CORS 配置 | 是否允许任意来源 |

**参考工具：** Burp Scanner、OWASP ZAP、MobSF、HCL AppScan、OWASP WSTG/API Top 10、Nuclei

> **注意：** 只对已获授权的目标使用。自动化发现是初筛线索，正式安全测试仍需人工介入。

---

## 8. 缺陷绩效分析

### 界面预览

![缺陷绩效分析](assets/images/screenshots/08_defect_performance.png)

### 工具定位

月底/季度末统计缺陷处理绩效，数据散落在 JIRA、TAPD、云效、禅道等平台里，手工汇总费时且口径不一。这个工具用一套统一模型接入多个数据源，按可配置的归因规则和 SLA 阈值自动统计，导出后即可做绩效复盘。

> 原「禅道绩效统计」已并入本工具，禅道用户仍可选「禅道（直连）」或「禅道（代理）」作为数据源。

### 核心能力

| 能力 | 说明 |
|---|---|
| 多数据源 | 禅道（直连/代理）、JIRA、TAPD、阿里云效；新增数据源只需注册适配器 |
| 声明式连接 | 连接字段由数据源注册项描述，页面自动渲染输入控件 |
| 可插拔规则 | 归因规则决定人员字段与 SLA 起止，SLA / 绩效规则可注册替换 |
| 超时明细 | 按一级 / 普通超时分级，导出前统一做公式注入清洗 |
| 质量健康分 | 四个结果型 KPI（超时响应率 / 一级超时占比 / 受影响人员占比 / 平均超时倍率）归一成 0–100 分与四档分层，支持导入上轮快照看偏移 |

### 使用流程

```
Step 1  选择数据源并填写连接信息
        禅道直连：host / port / database / user / password
        禅道代理 / JIRA / TAPD / 云效：按注册字段填写，Token / 密码不会写入导出产物

Step 2  连接并加载项目、角色、人员等元数据
        连接失败会明确提示「数据源连接失败：<原因>」

Step 3  设置统计周期、绩效维度、SLA 阈值与角色/人员范围

Step 4  点击「开始分析」，查看汇总与超时明细

Step 5  看「质量健康分」：0–100 综合分 + Elite/Strong/Moderate/Alert 四档；
        展开「趋势偏移」导入上一轮导出的快照 JSON，才比较分层与分数变化
Step 6  导出 CSV 或健康分快照 JSON（下轮作为基线）
```

> **注意事项：** 健康分只用于看趋势和定位问题，不建议当作个人绩效唯一依据。只有一份数据时不做趋势判断——导入的基线必须来自相同的 SLA 阈值与统计周期口径，否则分层变化没有可比性。

### 指标口径

| 指标 | 计算方式 |
|---|---|
| 基数 | 按归因规则统计到该人员的工作项数 |
| 超时响应数 | 超过对应优先级 SLA 阈值的工作项数量 |
| 超时响应率 | 超时工作项 / 基数；可切换为「超时占比」口径 |
| 有效工时 | 按 `[开始, 结束)` 半开区间逐小时累计，周末/节假日是否计入由 SLA 规则决定 |

> **重要建议：** 优先在数据库备份或影子环境验证统计逻辑，再对接生产数据库。统计结果建议结合项目背景和上下文解读，不建议单独以数字评价成员绩效。

---

## 9. 通用效率工具

### 文本对比工具

![文本对比工具](assets/images/screenshots/09_text_compare.png)

**工具定位：** 两段文本之间的差异对比，行级精确到词级，适合接口返回值对比、文档版本对比、代码片段 diff。

**核心功能：**

| 功能 | 说明 |
|---|---|
| 双栏导入 | 左右两侧分别粘贴文本或导入文件（txt/md/json/csv/log/yaml/doc/docx） |
| 规范化对比 | 支持忽略大小写、行首尾空白、连续空格、空行和标点/全部空白 |
| 结果概览 | 自动显示文本相似度、行相似度、词组相似度、首个变化位置与结构等价判断 |
| 行级与词级差异 | 行级差异表、词级高亮、差异组上一组/下一组导航 |
| 并排视图 | 带源行号的并排对照、可选未变化上下文、行内词级高亮、语法高亮选择 |
| 结构差异 | 两侧都是 JSON 时按路径对比，对象键顺序不算差异，数组顺序敏感，解析失败自动回退 |
| ZIP 文件对比 | 上传两个 ZIP，对比文件清单与共同文件的行级变化；有条目数/体积/路径安全上限 |
| 结果导出 | 支持 JSON、Markdown、Unified Diff、差异 CSV、TXT 摘要导出 |

**快捷操作：**
- 交换左右：快速切换基线文本和对比文本
- 载入示例：用接口返回示例快速体验差异分析
- 清空全部：一键回到初始状态

**使用流程：**
1. 在左右两栏输入或导入原始文本与对比文本
2. 按需开启忽略大小写、空白处理和空行忽略
3. 先看概览：查看相似度、变更组数、修改/新增/删除行数
4. 深入分析：到「行级差异」用「跳转到差异组」或上一组/下一组定位，勾选「行内词级高亮」看同一行里具体改了哪几个词
5. 需要逐行对照时勾选「并排查看差异」；要看未变化内容再勾选「并排显示上下文」，侧栏「语法高亮」只影响代码显示
6. 两侧都是 JSON 时切到「结构差异」；只想看键顺序是否变化，直接看「结构等价」结论
7. 想比两个目录导出的文件，切到「文件对比」上传两个 ZIP，可用 glob 过滤文件名
8. 按场景导出 Markdown 报告、统一 diff 或差异 CSV

> **场景举例：** 两次接口返回了不同的 JSON，把两次结果分别粘入左右栏。先看「结构差异」确认不是键顺序变化，再到「行级差异」按差异组定位字段，词级高亮会把字段值里的具体改动标出来。

> **边界提醒：** ZIP 文件对比最多 100 个文件、单文件 200 KB、总解压 2 MB；路径穿越、符号链接与加密条目会被跳过。它使用默认行级规则，不套用侧栏的忽略选项，也不做合并编辑。

---

### JSON 处理工具

![JSON处理工具](assets/images/screenshots/10_json_tools.png)

**工具定位：** 接口请求/响应 JSON 的日常处理中心，包含解析与格式化、数据对比、JSONPath 查询三大模块；对标 json_repair / json-formatter / JSONify 后补上了容错修复、结构统计与搜索、对比选项和实时查询。

#### JSON 解析与格式化

**主要功能：**
- 输入变化时本地语法校验（≤ 20 万字符），也可点「解析 JSON」拿到精确到行列与常见原因的报错
- 智能格式化与缩进调整（2 / 3 / 4 空格、Tab、紧凑）
- **容错修复**：合法 JSON 走严格快路径不动它；只有解析失败才尝试去注释、单引号转双引号、给裸键补引号、Python 字面量归一、去尾逗号和补齐括号，并逐条列出修复动作
- 结构统计：字符数、UTF-8 字节数、最大深度、键数、数组数、节点数
- 树形视图与子串搜索：按键名或标量文本查找，结果带 JSONPath 与命中位置
- 本地 UTF-8 文件上传（≤ 20 万字符）；不做 URL 加载，数据不出本机

**容错修复的边界（重要）：**
- 修复是启发式推断，**不保证与原意等价**，结果页会逐条标出动作，必须人工复核
- 输入 20 万字符、最多 12 步修复、单类编辑 1000 处；超限直接拒绝
- 不做 schema 引导修复、不做 hash 爆破、不执行输入里的任何程序

#### JSON 数据对比

对比两段 JSON 的结构和值差异：
- 字段存在性对比（一方有、一方没有的 key）
- 字段值对比（key 相同但 value 不同）
- 数据类型对比（同一 key 类型变化）
- 结构路径标注（精确定位到嵌套层级的差异）
- **可选比较口径**：忽略字符串首尾空格、忽略大小写、忽略数组顺序（多重集匹配）、仅比较结构（忽略标量的值与类型）
- **差异统计与筛选**：按「仅 JSON1 有 / 仅 JSON2 有 / 值类型差异」分桶，点击单选只改展示，不改报告口径

#### JSONPath 查询

用 JSONPath 表达式从复杂嵌套 JSON 中提取数据：
```
$.data.users[0].name          → 提取第一个用户的名字
$.data.users[*].email         → 提取所有用户的邮箱
$.data.orders[?(@.status==1)] → 过滤状态为1的订单
```

勾选「实时查询」后，输入或表达式变化就自动执行；默认关闭，避免大输入反复 rerun。结果仍可展开查看、复制与导出。

> **场景举例：** 大模型返回的 JSON 带了 `//` 注释和尾随逗号，先点「容错修复」看它改了哪几处，再人工确认；接口返回了一个嵌套很深的 JSON，用结构统计和搜索定位字段，或者直接用 JSONPath 提取。

---

### 正则测试工具

![正则测试工具](assets/images/screenshots/11_regex_tester.png)

**工具定位：** 正则表达式的编写、调试、逐段详解和代码生成一体化工具集，分为四个模块。

#### 正则表达式测试工具

**主要功能：**
- 实时测试正则表达式的匹配效果
- 支持多种匹配模式：全局、忽略大小写、多行、点号匹配行
- 提供替换功能，测试替换效果
- 显示详细的匹配结果：分组信息、行列号和唯一值提取
- 命令行高亮预览、最近使用表达式和 QA 场景示例
- 支持收藏夹导入导出、替换前后 Diff 和风险正则提示

#### 正则表达式代码生成器

从正则表达式直接生成多语言代码片段：

| 支持语言 | 示例 |
|---|---|
| JavaScript | `const regex = /^1[3-9]\d{9}$/g;` |
| Python | `import re; pattern = re.compile(r'^1[3-9]\d{9}$')` |
| PHP | `preg_match('/^1[3-9]\d{9}$/', $str)` |
| Java | `Pattern.compile("^1[3-9]\\d{9}$")` |
| Go | `regexp.MustCompile("^1[3-9]\\d{9}$")` |
| C# | `new Regex(@"^1[3-9]\d{9}$")` |
| Ruby | `/^1[3-9]\d{9}$/` |

可选操作类型（匹配 / 测试 / 替换），自定义 flags，直接沿用测试页当前表达式生成代码。

#### 从示例生成正则表达式

输入一批示例文本，自动生成能匹配这些示例的正则表达式：
- 简化复杂正则的编写过程，可识别重复子串并量化（`ababab` → `(?:ab){3}`，借鉴 grex）
- 自动测试生成结果在原文中的匹配效果
- 一键带回测试页面继续做边界调试

#### 表达式详解（逐 token 大白话解释）

把任意表达式拆成锚点、字符类、量词、分组、环视、分支等片段，逐段给出中文解释：
- 彩色片段把鼠标移上去即可看该段含义（悬停详情，借鉴 RegExr）
- 下方表格列出每一段的类别、说明与提示，含语法速查表（Reference）
- 内置引擎差异注意事项：详解以 Python `re` / PCRE 为主，执行仍以当前引擎为准
- 非法或不完整的表达式同样能解析，但「能解释」不等于「能编译通过」；可一键带回测试页继续验证

> **场景举例：** 要验证手机号格式校验接口，在代码生成器里输入手机号正则，选 Java，直接把代码片段复制给开发核对正则是否一致。

---

### 日志分析工具

![日志分析工具](assets/images/screenshots/12_log_analysis.png)

**工具定位：** 分析测试日志，支持多条件组合查询、日志导入和高级筛选，从大量日志里定位问题。

#### 智能数据导入

| 导入方式 | 说明 |
|---|---|
| 文件上传 | 支持 .txt / .log / .csv / .jsonl / .ndjson，以及 .gz / .zip 压缩包（自动解压） |
| 直接粘贴 | 把日志文本直接粘入文本框 |
| 内置示例 | 一键加载内置样例，快速体验过滤和洞察能力 |

**智能解析能力：**
- 自动识别 JSONL / CSV / Syslog / Web 访问日志 / 键值对 / 纯文本，并在概览页显示识别结果
- CSV 自动识别列结构，支持数据预览
- JSONL 自动检测 JSON 格式列并提取内部字段
- 支持混合格式日志（纯文本 + JSON 混排）

#### 多条件组合查询

- **AND/OR 逻辑**：所有条件同时满足（AND）或任一条件满足（OR）
- **动态条件管理**：实时添加、删除、修改筛选条件
- **实时条件预览**：调整条件后过滤结果与统计自动刷新，无需手动触发

#### 高级筛选能力

**快速预设（一键应用）：**
- 仅错误：只看 ERROR 级别
- 5xx 问题：只看 HTTP 5xx 状态码
- 认证失败：只看 401/403
- 隐藏调试：过滤 DEBUG 级别，只看有效信息
- **条件预设**：把当前过滤条件命名保存，之后一键复用或删除

**文本条件筛选：**

| 筛选维度 | 说明 |
|---|---|
| 日志级别 | 多选（ERROR / WARN / INFO / DEBUG / 其他） |
| 关键词 | 支持包含和排除两种模式 |
| IP 地址 | 支持单个 IP 或 CIDR 网段 |
| 状态码 | 逗号分隔多值（如 200,404,500） |
| 布尔条件 | 仅显示错误 / 隐藏调试 |

**洞察分析（自动统计）：**
- 日志级别分布统计与按分钟（可自定义分桶）的级别堆叠直方图
- 标签分面：把 `key=value` 与 `[组件]` 作为标签，查看高贡献取值
- Top N 接口路径（访问量最高的接口）
- Top N IP 地址
- 状态码分布
- 异常消息聚类
- 阈值告警：自定义错误行数 / 慢日志条数 / 错误占比，达到阈值时在概览页提示（填 0 关闭）

> **场景举例：** 测试过程中服务出现 500 错误，从日志里快速定位。上传日志文件，点「5xx 问题」预设，所有 5xx 请求立刻过滤出来，再加关键词条件缩小范围，定位到具体的错误接口和堆栈。

#### CSV / JSON 高级过滤器

对于结构化日志（CSV 或 JSON 格式），支持额外的字段级过滤：

1. 加载文件后，工具自动识别字段列表
2. 选择要过滤的字段（如 `status_code`、`path`、`user_id`）
3. 设置过滤条件（等于/包含/大于/小于）
4. 过滤范围可切换：全部数据 / 已过滤集合（逐层收窄）

#### 全文搜索（高级模式）

- **正则模式**：输入正则表达式进行模式匹配（如 `ERROR.*timeout`）
- **上下文行数**：匹配行前后各显示 N 行（适合定位异常上下文）
- **搜索范围**：可限定在已过滤的结果集内搜索，避免噪音干扰
- **导出路径**：搜索结果可单独导出为 CSV 或 TXT

---

### 字数统计工具

![字数统计工具](assets/images/screenshots/13_word_counter.png)

**工具定位：** 做文本内容分析，包括字数统计、频率分析、文本清洗、可读性评分和发布前字数检查，适合测试文档分析、内容质量核查、词频挖掘和文案尺寸核对。

**支持的输入格式：** 手动输入 · txt · md · json · csv · log · doc · docx

#### 核心统计指标

| 指标 | 统计规则 |
|---|---|
| 字符数（含空格） | 包括所有可见和不可见字符 |
| 字符数（不含空格） | 排除空格、换行、制表符 |
| 单词数 | 按空格分隔的单词为单位 |
| 行数 | 按换行符分隔 |
| 段落数 | 按连续换行符分隔的文本块 |
| 平假名 / 片假名 | 分别按 U+3041–U+309F、U+30A0–U+30FF 统计；汉字仍归入「中文字」，Unicode 无法区分中文汉字与日文汉字 |

#### 六大功能模块

**基础统计 & 概览**
实时显示字符数、词数、行数、段落数，以及中英文字符占比、标点比例和空白比例。

**频率分析**
- 高频关键词（Top N，可过滤停用词）
- 重复行检测和统计
- 常见字符频率分布图

**文本预处理 & 清洗**
- 去除首尾空白（Trim）
- 连续空格折叠（多空格→单空格）
- 连续空行合并（多空行→单空行）
- 清洗后可回填到输入框继续统计

**结构诊断**
识别潜在问题：重复段落、超长行、异常空白、编码异常字符。

**写作目标追踪**
设置目标字数和字符数，进度条实时展示完成度，用于测试文档或报告的篇幅管控。

**可读性与发布检查**（「可读性与渠道」标签）
- 英文可读性：Flesch 易读度、Flesch-Kincaid 年级、Gunning Fog，按 Text-Statistics 的原始系数计算；中文/日文文本会明确标注「仅适用于英文」，不会给出误导性年级数
- 音节数按规则估算（同音异义词无法按上下文区分），超长 token 截断，词尾静音 e 按常规规则处理
- 三档时长：朗读 150 / 常规（可调，默认 220）/ 快速浏览 400，按「阅读单元」统一估算
- 六个渠道上限：X 推文 280、短信 160、Instagram 简介 150、Instagram 正文 2200、LinkedIn 帖子 3000、Facebook 帖子 63206，显示当前、上限、剩余和是否超出

#### 多格式导出

| 格式 | 内容 |
|---|---|
| JSON | 完整统计数据（适合脚本处理） |
| CSV | 表格形式的频率统计 |
| TXT | 纯文本报告 |
| Markdown | 带格式的统计报告 |

> **场景举例：** 测试报告要求字数不少于 2000 字，把报告草稿粘入工具，一秒显示字符数和进度条，确认达标再提交。

---

### 时间处理工具

![时间处理工具](assets/images/screenshots/14_time_processor.png)

**工具定位：** 处理时间相关数据，包括时间戳转换、SLA 计算、Cron 预测和性能数据分析。

#### 12 个子工具

| 子工具 | 功能 |
|---|---|
| **时间戳转换** | 秒级/毫秒级互转，自动识别格式，支持批量粘贴混合格式并导出 |
| **时间换算** | 秒/分/时/天/周/月/年之间的单位换算 |
| **日期计算器** | 日期加减、工作日偏移、区间天数计算、节假日感知 |
| **日期信息查询** | 查询指定日期的星期、季度、周数、是否工作日 |
| **时间间隔格式化** | 把秒数格式化为易读的「X天X时X分X秒」 |
| **星座/生肖查询** | 根据出生日期查询星座和生肖 |
| **测试数据生成** | 生成指定范围内的随机日期序列 |
| **SLA 计算器** | 输入起始时间和 SLA 时限（小时），计算到期时间（支持工作日模式） |
| **性能测试工具** | 输入响应时间数组，计算 P50/P90/P95/P99、平均值、最大值 |
| **定时任务分析** | 解析 Cron 表达式，预测未来 N 次执行时间 |
| **时区对照** | 同一时刻在全球主要城市时区的对照 |
| **语义时间** | 相对时间、日历期与精确时长、严格解析、区间判断、ISO 周历与 dayjs 风格格式化 |

#### 重点功能说明

**批量时间戳转换**
支持粘贴混合格式的时间数据（秒级时间戳、毫秒级时间戳、ISO 8601、日期字符串混排），一键全部转换并导出结果。
```
输入示例：
1712361600
1712361600000
2026-04-06 09:30:00
2026-04-06T01:30:00Z
```

**SLA 计算器**
设置工作时段（如 9:00-18:00）和节假日日历，输入起始时间和承诺响应小时数，精确计算 SLA 到期时间（排除非工作时间）。

> **场景举例：** P1 Bug 要求 24 小时内响应，Bug 提交于周五下午 5 点，工具自动算出到期时间是下周一上午 10 点（排除周末）。

**Cron 表达式分析**
```
输入：0 9 * * 1-5
预测：
  2026-04-13 09:00:00 (周一)
  2026-04-14 09:00:00 (周二)
  2026-04-15 09:00:00 (周三)
  ...
```

> **注意：** 节假日感知功能（工作日计算）支持中国、美国等多个国家的法定节假日日历。

**语义时间（高级能力 → 语义时间）**
借鉴 dayjs / Joda-Time / date-fns 的表达方式，解决“算得出但说不清”的问题：

- **相对时间**：把两时刻之差说成“3 天前 / in 2 hours”，月/年按 30/365 天近似并标注“约”。
- **日历期与精确时长**：Joda-Time 把 Period 与 Duration 分开——1 个月长短不固定，不等于 30 天。结果同时给出年/月/日分解、精确秒数与 ISO-8601 周期串；月偏移按目标月最后一天钳制（1 月 31 日加 1 个月落在 2 月 28/29 日）。
- **严格格式解析**：对标 dayjs customParseFormat，要求文本与格式化结果逐字一致，`2026-4-6` 这类非补零写法会被拒绝；宽松解析请用「时间戳转换」。
- **区间语义**：默认左闭右开 `[start, end)`，相邻区间不重叠；枚举含首尾、单次上限 100 天；同时给出日历日/周/月/年差与精确秒数（23:59→次日 00:01 是 1 个日历日，但精确只有 120 秒）。
- **ISO 周历**：按 ISO 周历年归属，`2024-12-30` 属于 `2025-W01`，按周统计时不能与日历年份混用。
- **高级格式 token**：支持 Q 季度、Do 序数、X/x 时间戳、WW 周序号、`[]` 字面量，逐字符扫描实现，不接受用户正则。

---

### IP/域名查询工具

![IP/域名查询工具](assets/images/screenshots/15_ip_lookup.png)

**工具定位：** 查网络相关信息，包括 IP 归属地、域名解析、格式转换、子域名和备案查询，用于接口联调和网络排查。

#### 四大查询模块与本地语义层

**① 基本信息查询（单条）**
支持输入：IPv4、IPv6、域名、URL（自动提取 host）

输出信息：
- 归属地（国家 / 省份 / 城市）
- 运营商和 ASN 信息
- DNS 解析记录（A/AAAA 记录、rDNS 反查）
- 首选 IP、地址数量、解析状态
- 一键导出 JSON

**② 批量查询（混合输入）**
- 支持 IP / 域名 / URL 混合输入，每行一条
- **上限：单次最多 50 条**（超出请分批）
- 自动去重处理
- 结果导出 CSV 或 JSON

**③ IPv4 格式转换**
支持各种 IPv4 表示格式互相转换：

| 格式 | 示例 |
|---|---|
| 点分十进制 | `192.168.1.1` |
| 十进制整数 | `3232235777` |
| 十六进制 | `0xC0A80101` |
| 点分十六进制 | `0xC0.0xA8.0x01.0x01` |
| 二进制 | `11000000.10101000.00000001.00000001` |

**④ 资产扩展查询**
- 子域名发现（基于证书透明日志和公开接口）
- 旁站查询（查询同 IP 上的其他站点）
- ICP 备案查询（建议以工信部官网复核为准）

**⑤ IP 语义层（本地计算，不联网）**
- **子网计算**：输入 `192.0.2.10/24` 或 `IP 掩码`，给出 CIDR、掩码/反掩码、广播地址、可用地址首末范围与地址总数。IPv6 不显示掩码与广播地址。
- **EUI-64**：填 MAC 与 `/64` 前缀，按 U/L 位翻转 + 插入 `ff:fe` 推导 SLAAC 地址；这是推导结果，不代表设备实际已分配。
- **日志提取 IP**：粘入 Nginx / 防火墙 / CDN 原始日志，本地逐 token 提取 IPv4 / IPv6，去重计数并按 /24（IPv4）或 /64（IPv6）聚合。单次最多扫描 20 万字符、展示 200 个唯一 IP，超出会明确截断。
- **归属对照**：按 `国家|省份|城市|运营商|ISO` 五字段并列两个来源，逐字段标出一致或分歧；字段里的竖线会替换为斜杠以免破坏分隔。
- **WHOIS 解析**：识别域名 / TLD / IP / ASN 并给出服务器提示与 5 秒超时建议；解析用户粘贴的原始 WHOIS 文本为字段、状态和域名服务器。

> **注意：** IP 语义层完全在本地计算与解析文本，不发起 WHOIS / 情报 / 归属查询。归属数据仍来自既有在线源或用户粘贴，本工具只做格式归一与并列对照，不保证数据本身正确；WHOIS 字段没有统一标准，正式结论以注册局原始返回为准。

> **注意：** 资产扩展结果依赖第三方公开接口，数据仅供参考，不建议直接作为安全评估的权威依据。

> **场景举例：** 测试环境接口请求超时，打开批量查询，把相关域名和 IP 全部粘入，确认解析是否正常、归属地是否符合预期。

---

### 加密/解密工具

![加密/解密工具](assets/images/screenshots/16_crypto_tools.png)

**工具定位：** 接口参数加解密、哈希生成、编码转换与未知编码拆解的全集工具，覆盖测试中最常见的密码学操作；全部在本机计算，无需写代码、不上传输入。

#### 六个标签页

**① 编码转换**

| 编码类型 | 用途 |
|---|---|
| Base64 / Base64 (URL-safe) | 二进制数据与文本相互转换，JWT / query 参数常见 |
| URL 编码 | 处理请求参数中的特殊字符（空格、中文、符号） |
| HTML 编码 | HTML 实体字符处理（`&amp;`、`&lt;` 等） |
| Unicode 编码 | Unicode 转义序列（`\u4e2d\u6587`） |
| 十六进制 | 文本与 Hex 互转，另有「Hex → Base64」用于复制二进制 |

- 顶部搜索框按操作名或用途过滤，选中「自动运行」（Auto Bake）后，输入变化会立即刷新结果。
- Auto Bake 只用于编码/解码与摘要/HMAC，PBKDF2、对称加密和 RSA 仍需手动点击。

**② 智能解码（对标 CyberChef Magic / Ciphey）**

- 自动尝试 Base64、Hex、URL、HTML、Unicode、ROT13、Atbash、反转的组合，最多 5 层、12 个候选、2 秒预算。
- 输出会给出可信度、解码链和每一步中间结果；可填「线索子串」约束结果（只做子串匹配，避免 ReDoS）。
- 输入上限 20,000 字符；明文判定是启发式，短文本、非英文和近似密钥都可能误判，必须人工复核。

**③ 配方流水线（对标 CyberChef）**

- 按顺序串起最多 6 步编码/解码操作，每步输出单独展示，便于定位是哪一层出错。
- 「导出配方 JSON」复制的是操作名列表，不含输入内容；粘贴回文本框点「导入配方」即可复现。

**④ 摘要与派生**

- 摘要：MD5、SHA1、SHA224、SHA256、SHA384、SHA512；MD5 同时给出 32/16 位大小写四种格式。
- HMAC：使用 MD5 / SHA 系列，密钥单独输入且默认隐藏。
- PBKDF2：手动迭代次数，或选 PIM 换算（`15000 + PIM × 1000`，默认 PIM 10）；可叠加最多 3 个密钥文件。
- **边界：** 密钥文件与本 PIM 换算只借 VeraCrypt 的认证因子思路做本地 KDF 演练，**不兼容 VeraCrypt**，不生成/读取容器，也不提供隐藏卷；PIM 忘了等同于密码丢失。口令最多 4096 字节、密钥文件单个 256 KB / 总量 2 MB / 最多 3 个。

**⑤ 对称加解密（AES / DES / 3DES）**

- 当前支持 ECB、CBC 两种模式；ECB 明确标为兼容性用途，DES / 3DES 提示已废弃。
- 界面实时校验密钥长度与 IV 长度，可一键生成随机密钥/IV。
- 密钥、IV 与密文都可选 text / hex / base64 格式，密文输出可选 base64 / hex。

**⑥ RSA 工具**

- 生成 2048 / 3072 / 4096 位 RSA 密钥对，可选私钥口令；已有密钥需勾选「允许覆盖」才会重新生成。
- 使用 OAEP-SHA256，界面显示当前公钥单次可加密的最大明文字节数；私钥默认隐藏，可单独下载。
- 长文本建议先对称加密，再用 RSA 保护对称密钥。

#### 使用流程

```
选标签页 → 输入内容 → 配置参数（算法/密钥/IV/PIM）
→ 执行操作 → 看结果 / 解码链 / 中间结果 → 下载交付
```

> **场景举例：** 接口参数里套了 ROT13 → Base64 → Hex，粘进「智能解码」点一次就能看到三层解码链。验证回调签名时，用 HMAC-SHA256 + 密钥生成签名，或开启 Auto Bake 边改参数边比对。需要复现一组固定步骤时，用「配方流水线」导出 JSON 给同事。

---

### 图片处理工具

![图片处理工具](assets/images/screenshots/17_image_processor.png)

**工具定位：** 生成测试图片上传接口用的文件，能控制文件大小、批量生成多档图片，也支持格式转换和编辑。

#### 七大处理功能

**① 格式转换 & 质量调整**

| 支持格式 | 说明 |
|---|---|
| JPG / JPEG | 有损压缩，支持质量调整（1-100） |
| PNG | 无损压缩，不支持 quality 参数（忽略设置） |
| WEBP | 现代格式，支持质量调整（1-100） |
| GIF | 动图格式 |
| BMP | 无压缩位图 |

三种压缩模式：质量优先 / 体积优先 / 平衡模式

> **注意：** PNG 格式不支持 quality 参数，该设置会被忽略；GIF 转换为其他格式时只保留第一帧。

**② 指定文件大小**
精确控制输出图片的目标大小（KB 或 MB），工具自动在质量和体积之间迭代压缩。

内置常用上传边界包，**一键批量生成多档测试图片并打包下载 ZIP**：

| 预设档位 | 用途 |
|---|---|
| 50 KB | 头像/缩略图上传下限测试 |
| 100 KB | 常见图片大小限制 |
| 200 KB | 中等大小限制测试 |
| 500 KB | 较大图片测试 |
| 1 MB | 1MB 边界值测试 |
| 2 MB | 常见最大上传限制测试 |
| 5 MB | 超大图片边界测试 |

> **场景举例：** 测试头像上传接口，要求文件不超过 2MB。批量生成 1.9MB、2MB、2.1MB 三档，分别上传，验证边界处理逻辑。

**③ 调整尺寸**
- 自定义宽高（像素）
- 按比例缩放（指定宽度或高度，另一边自动计算）
- 预设尺寸（1:1 正方形 / 16:9 宽屏 / 4:3 标准 / 3:2 照片 / 9:16 竖屏）
- 重采样算法：LANCZOS（高质量）/ BILINEAR（平衡）/ NEAREST（快速）

**④ 图片翻转**
- 上下翻转
- 左右翻转
- 同时翻转（180° 等效）

**⑤ 图片旋转**
- 任意角度旋转（0-360°）
- 背景填充色自定义（旋转后露出的角落区域）

**⑥ 图片裁剪**
- 手动区域裁剪（指定坐标和尺寸，默认方式）
- 按比例裁剪（居中裁剪到指定宽高比）
- 交互式裁剪器（可选）：`streamlit-cropper` 在部分 Streamlit Cloud 环境下 iframe 高度会失控膨胀，把功能按钮顶出视口（issue #598）。因此**默认使用数值微调**；只有主动在「裁剪交互」里选「拖拽裁剪框」才会加载该组件。若页面被撑高或按钮错位，切回「数值微调」即可。

**⑦ 添加水印**
- 文字水印，支持中文
- 自定义字体大小、颜色、透明度、位置

> **预览尺寸是固定的**：所有预览图（原图 / 转换 / 尺寸 / 翻转 / 旋转 / 裁剪 / 水印）都被限制在 560×360 以内。以前一律按容器全宽渲染，160×100 的小图会被拉到 700px 高，把下面的功能按钮顶到首屏以外。要看细节就下载原尺寸文件，别盯着预览判断画质。

**⑧ 图片体检（对标 ImageMagick / Squoosh / Upscayl）**

图片工具的最后一个标签页，解决「算得出但说不清」的问题，四个子区：

- **属性报告**：一次给出格式、尺寸、模式、DPI、透明通道、帧数、RGB 均值与建议导出格式。超大图按采样统计像素，报告会标明采样与否。EXIF 摘要只用于排查问题，导出默认不保留 EXIF（可能含定位信息）。
- **差异对比**：上传第二张图与原图逐像素对比，给出 PSNR、RMSE、差异像素数与差异区域框。两张图尺寸不同会直接报错，不会静默缩放掩盖问题——截图回归里尺寸不同本身就是缺陷。PSNR 超过 40dB 通常肉眼难辨，要同时看差异占比与差异区域。
- **质量阶梯**：对 JPG/WEBP 生成多档质量（最多 10 档）的体积与 PSNR 对照表，挑一个够用又省空间的档位，可直接下载其中一档。无损格式（PNG/GIF/BMP）没有质量参数，不适用。
- **放大增强**：插值放大（1–8 倍，可选重采样算法）加 USM 锐化开关。**能力边界**：插值放大不会生成真实细节，不能替代 AI 超分，也无法修复失焦或运动模糊；真需要 AI 超分请用 Upscayl（需 Vulkan GPU）。

---

### BI 数据分析工具

![BI数据分析工具](assets/images/screenshots/18_bi_analysis.png)

**工具定位：** 验数工具，支持数据质量诊断、统计分析、趋势可视化和报告导出，不用写 SQL 或 Python。

#### 支持的数据格式

| 格式 | 说明 |
|---|---|
| CSV | 自动检测分隔符（逗号/制表符/分号） |
| Excel（.xlsx/.xls） | 支持多工作表切换，加载前选择目标 Sheet |
| JSON | 数组格式 / 对象格式 / 行对象格式（JSON Lines） |

#### 数据加载后的自动识别

加载数据后，工具自动识别：
- 总行数、总列数、缺失值数量、重复行数量
- 完整率（%）和内存占用
- 时间列、数值列、JSON 列（可展开分析）

#### 分析标签总览

**场景洞察**
自动识别数据的业务场景类型，给出核心指标建议：
- 测试执行报告：用例通过率、失败分布、耗时分析
- 接口日志：状态码分布、慢接口 Top N、延迟 P95/P99
- 埋点事件：UV/会话数、平台分布、事件漏斗
- 业务报表：金额汇总、维度聚合、趋势变化

**质量诊断**
自动识别数据质量问题：
- 缺失值（哪些字段缺失、缺失率）
- 重复行（完全重复的记录）
- 常量列（只有一个唯一值的列，通常是无效字段）
- 高基数字段（唯一值过多，通常是 ID 类字段）
- JSON 字段（可进一步展开分析的嵌套字段）

**测试校验**
内置测试常用的数据验证规则：
- 必填字段（检查指定列是否有空值）
- 唯一键约束（检查是否有重复主键）
- 非负数约束（检查数值列是否有负数）
- 时间格式校验（检查时间字段格式一致性）

**分析工作台**
- 统计分析：均值/中位数/标准差/分位数/频率分布直方图
- 透视分析：分组聚合（类似 Excel 数据透视表）
- 时间趋势：时间序列折线图、环比/同比
- 图表工作台：对标 Superset / Metabase / Redash 的五项能力
  - 全局过滤：多个条件按 AND 组合，所有图表与字段 X-Ray 共用同一份过滤结果
  - 计算指标：用已有字段和 + - * / () 定义派生指标（如「销售额 / 订单数」），走 AST 白名单，不执行任意代码
  - 图表预设：命名保存当前配置，可复用、删除，或一键铺成多卡片仪表盘
  - 字段 X-Ray：一键看字段类型、缺失率、唯一值、Top 5 取值和推荐图表
  - 指标告警：给图表指标设上下限（填 0 关闭），聚合均值越界直接提示

**导出报告**
- Excel 多 Sheet（数据概览 + 各分析标签结果）
- CSV 明细
- HTML 可视化报告（适合分享和存档）

#### 推荐使用路径

```
1. 上传数据文件并加载（Excel 先选 Sheet）
   ↓
2. 「场景洞察」确认字段语义和核心指标
   ↓
3. 「质量诊断」+「测试校验」排掉脏数据问题
   ↓
4. 按角色进入对应分析页（测试/开发/大数据/业务）
   ↓
5. 「图表与导出 → 图表工作台」设全局过滤、加计算指标、保存预设或生成仪表盘
   ↓
6. 「导出报告」输出可视化报告
```

> **注意：** 先排掉质量问题再做分析，基于脏数据的统计结论不可靠。图表预设只保存在当前会话，刷新或切换数据集会清空；需要长期留档请导出报告。

> **场景举例：** 收到一份测试执行记录 Excel，上传后「场景洞察」自动识别为「测试执行报告」，直接展示用例通过率、失败分布和平均耗时，不需要手动算。

---

### 正则测试工具（字段提取向导）

**工具定位：** 正则表达式工具集在之前章节已介绍了三个标签页（测试/代码生成/示例反推），这里补充第四个标签：**字段提取向导**。

#### 字段提取向导

专门面向接口响应和日志场景，帮你快速从文本里提取结构化字段。

**工作流：**
```
1. 输入字段名（如 userId、traceId、errorCode）
2. 粘入待提取的原始文本（接口响应/日志内容）
3. 工具自动推荐候选正则模式（基于字段名语义）
4. 选择候选项后，自动带回正则测试页继续精调
5. 循环调试直到匹配结果符合预期
```

**内置预设的 QA 场景示例：**

| 场景 | 示例正则 |
|---|---|
| 接口响应字段提取 | `"traceId"\s*:\s*"([^"]+)"` |
| 日志关键字段定位 | `ERROR\s+\[(?P<trace>[A-Z0-9-]+)\]\s+(.+)` |
| URL 参数批量清洗 | `([?&]token=)[^&]+` |
| 手机号脱敏 | `1[3-9]\d{4}(\d{4})` |
| 接口路径提取 | `(?:GET|POST|PUT|DELETE)\s+(/[^\s]+)` |

> **场景举例：** 日志里有几百行请求记录，需要提取所有出现了 ERROR 的 traceId。打开字段提取向导，输入 `traceId`，工具推荐正则候选，选一个带入测试页验证，确认匹配无误后一键提取全部结果。

---

## 10. 典型工作流

### 工作流 A：需求截图 → 测试用例（30 分钟内）

```
1. 打开「测试用例生成器」
2. 上传需求截图或原型图 → OCR 识别文字
3. 在「结构化补充」里填入业务规则和验收标准
4. 查看「需求分析助手」提示的覆盖维度和待确认项
5. 选择模型和目标用例数，生成
6. 筛选查看，导出 Excel/CSV 到测试管理工具
```

---

### 工作流 B：接口文档 → 自动化回归（半小时内）

```
1. 打开「接口研发辅助」
2. 导入接口文档 → 文档标准化 → 接口体检
3. 如有版本迭代 → 变更分析 → 生成回归清单
4. 打开「接口自动化测试」
5. 导入整理好的文档 → 生成脚本 → 配置 Base URL 和认证
6. 执行测试 → 下载 HTML 报告
```

---

### 工作流 C：联调前准备

```
1. 「数据生成工具」→「测试场景造数」→ 生成联调数据集并导出 CSV
2. 「接口研发辅助」→「Mock 服务生成」→ 生成可运行的 Mock 脚本
3. 「接口研发辅助」→「调试代码片段」→ 生成 curl/Python 调试代码
4. 「JSON 处理工具」→ 格式化和验证请求参数
5. 「加密/解密工具」→ 处理需要加密的请求字段
```

---

### 工作流 D：上线前安全基线检查

```
1. 「接口安全测试」→「API 文档安全」→ 导入接口文档，执行基线检查
2. 查看 OWASP API Top 10 对照结果，整理高风险问题
3. 如有移动端包 → 「移动包静态扫描」→ 上传 APK/IPA，查看扫描报告
4. 如有 Web 入口 → 「Web 站点基线扫描」→ 检查安全响应头和暴露面
5. 对核心接口 → 「接口性能测试」→ 轻量压测（5~10 并发确认基线）
6. 整合报告，归档到 workspace/reports/
```

---

### 工作流 E：问题日志定位

```
1. 打开「日志分析工具」
2. 上传日志文件或粘贴日志文本
3. 点「5xx 问题」或「仅错误」快速预设
4. 添加关键词条件（如接口路径、错误码）缩小范围
5. 查看「洞察分析」确认高频异常来源
6. 定位到具体错误行，复制上下文给开发
```

---

## 11. 验收工作流与人工签字

前面各章讲的是「怎么用工具产出结果」。这一章讲产出之后的事：**这份结果能不能交付，谁说了算**。

工具跑完会生成产物，你得自己判断它能不能交付。人工肉眼看一遍，容易看漏，口径也会不一致，事后说不清谁确认的。验收分三步：**机器按标准逐条检查 → 人对语义项确认 → 全过程留痕**。面板接在每个工具页的「📚 运行记录」里，不用打开别的页面。

### 11.1 设计思路：三个对象分开

这套能力借鉴了 SoduWork 的一个设计，把三件事分开：

| 对象 | 是什么 | 存在哪 |
| --- | --- | --- |
| **工作流（WorkflowSpec）** | 可复用的「做法 + 验收标准」，不绑具体公司、模型、密钥 | 注册中心，全局共享 |
| **绑定（binding）** | 某次运行中，工具 + 用户的具体输入 | 只在当次页面会话里 |
| **运行记录（RunRecord）** | 每次执行的事实：产物指纹、验收报告、人工签字 | `workspace/reports/task_runs/*.jsonl` |

好处是同一套验收标准可以套到任何一次运行上，而每次运行的证据和签字互不混淆。工作流是**不可变**的（frozen dataclass），要覆盖同名定义必须显式传 `replace=True`，避免误改。

### 11.2 完整操作步骤

1. 正常用工具跑一次，产出结果（比如生成一批用例、一份接口报告）
2. 滚动到页面下方 **📚 运行记录**，找到这次运行，展开详情
3. 详情底部是「验收与签字」区，先在 **验收工作流** 下拉框选一条：
   - 默认会选中当前工具的专属工作流（比如测试用例页默认选「测试用例交付验收」）
   - 通用工作流对全部工具可见，排在最前
   - 下拉标签带版本号，如 `测试用例交付验收 · v1.0.0`
4. 点 **运行验收**。面板会列出逐条证据：
   - **✓ 通过**（绿色）：机器判定通过
   - **× 未通过**（红色）：机器判定失败，后面附具体原因
   - **◔ 待人工确认**（橙色，带「人工确认」标记）：机器不判定，留给人
   - 顶部汇总显示「机器校验通过 / 未通过」和「待人工确认 N 项」，并显示产物指纹
5. 如果任务成功、且机器项全部通过，签字区会出现：填 **签字人**（默认「本机用户」）和 **签字说明**（可选），点 **签字确认交付**
6. 签字后该条运行显示绿色签字卡：谁签的、什么时候、说明是什么。想反悔点 **撤销签字**

### 11.3 签字门槛为什么这么设

签字按钮不是随便就能点的，必须同时满足：

- 任务执行状态是**成功**
- 这条运行**挂了验收报告**
- 报告里**机器可判定项全部通过**

语义类项目（`manual` 类型，比如「用例是否覆盖了需求的验收标准」「鉴权与数据是否已脱敏」）**不阻止签字**。机器对这类判断给不出可靠结论，做成自动检查会假通过。系统标成「待人工确认」，签字人签字即担责，「谁确认的」成为一条可追溯记录。

如果门槛没满足，签字区会直接告诉你差在哪：「签字条件：任务执行成功，且验收报告中机器可判定项全部通过。」

### 11.4 内置的四条工作流

| key | 名称 | 适用工具 | 验收标准 |
| --- | --- | --- | --- |
| `generic_output` | 通用交付验收 | 全部 | 结果非空、无占位符、无明文凭据 |
| `test_case_delivery` | 测试用例交付验收 | 测试用例生成器 | 用例非空、内容完整度≥80 字、含「用例/步骤/预期」章节、无占位符、无凭据、人工确认覆盖度 |
| `json_output` | 结构化数据验收 | 全部（尤其 JSON/数据生成） | JSON 可解析、无占位符、无明文凭据 |
| `api_case_delivery` | 接口用例交付验收 | 接口自动化测试 | 用例非空、含请求或断言信息、无明文凭据、人工确认脱敏 |

工作流的 `tool` 字段为空表示通用；非空时只对指定工具可见（同时通用工作流也仍可见）。

### 11.5 十个检查器的判定规则

验收标准由 `core.verification.CHECKERS` 里的 10 个确定性检查器执行。产物会先统一转成文本（dict/list 序列化为 JSON，其它取 `str()`），再逐条检查：

| check | 判定规则 |
| --- | --- |
| `non_empty` | 文本 strip 后非空 |
| `min_chars` | 字符数 ≥ `expected`（如 80） |
| `max_chars` | 字符数 ≤ `expected` |
| `contains_all` | 文本包含 `expected` 列表里的**全部**关键词 |
| `contains_any` | 文本包含 `expected` 列表里的**任一**关键词 |
| `not_contains` | 文本**不含** `expected` 列表里的任何关键词 |
| `no_placeholder` | 不含 `TODO` / `待补充` / `{{}}` / `xxx` 等占位内容 |
| `no_secret` | 不含 `api_key` / `token` / `password` 等明文凭据模式 |
| `json_parseable` | 整段或从中提取的 JSON 块能被 `json.loads` 解析 |
| `manual` | 恒返回「需提出人签字确认」，不计入机器门槛 |

每条标准有 `required` 开关：只有 `required=True` 的机器项才影响 `automated_passed`。报告里还有产物指纹（结果文本 SHA-256 前 16 位），双击核对时能确认验收的是当时那份产物，而不是后来改过的。

### 11.6 审计记录长什么样

每次验收、签字、撤销都会往 `workspace/reports/task_runs/<命名空间>.jsonl` 追加一条事件，逐行是 JSON：

```json
{"event": "verification", "run_id": "...", "tool": "测试用例生成器", "at": "2026-11-27T...", ...}
{"event": "sign_off", "run_id": "...", "by": "张三", "note": "已核对覆盖度", "at": "...", ...}
{"event": "sign_off_revoked", "run_id": "...", "at": "...", ...}
```

命名空间默认按工具隔离。撤销签字**不会删除**历史事件，只会追加一条 `sign_off_revoked`。审计记录只增不改，能回答「这个签字曾经存在过、后来被谁撤了」。运行记录详情里同时保存验收报告、签字人、签字时间和结果指纹，浏览器关掉再打开仍在。

### 11.7 接入自定义工作流

团队有自己的交付标准时，不用改任何页面代码，注册一条工作流即可：

```python
from qa_toolkit.core.workflow_registry import WorkflowSpec, CriterionSpec, register_workflow

register_workflow(WorkflowSpec(
    key="my_team_delivery",
    name="我的团队交付验收",
    tool="数据生成工具",              # 留空 = 通用，任意工具可见
    description="我们组的造数交付标准。",
    version="1.0.0",
    steps=("生成结果", "独立校验", "负责人签字"),
    criteria=(
        CriterionSpec("non_empty", "结果非空", "non_empty"),
        CriterionSpec("fields", "含关键字段", "contains_all",
                      expected=["姓名", "手机号"], description="至少要有这两列"),
        CriterionSpec("review", "业务规则确认", "manual",
                      description="由负责人确认数据符合业务规则"),
    ),
    tags=("团队", "造数"),
    source="my-team",
))
```

`CriterionSpec` 字段说明：

| 字段 | 含义 |
| --- | --- |
| `key` | 标准唯一标识 |
| `label` | 面板上显示的名称 |
| `check` | 检查器名，必须是 11.5 节那 10 个之一 |
| `expected` | 检查器参数（关键词列表、长度阈值等），`manual` 时可不填 |
| `required` | 是否影响机器门槛，默认 `True` |
| `description` | 补充说明，会显示在证据里 |

注册后刷新页面即可在下拉框看到。同名覆盖：`register_workflow(spec, replace=True)`。要恢复内置工作流（清空自定义项）：`reset_workflows()`。

纯 Python 里也能直接跑验收，适合接进 CI 或脚本：

```python
from qa_toolkit.core.verification import verify_workflow

report = verify_workflow("generic_output", "生成的产物文本", tool="测试用例生成器")
print(report.automated_passed, report.manual_pending, report.score)
for item in report.results:
    print(item.label, item.passed, item.evidence)
```

---

*最后更新：2026-11-27*
