# CodeQL 告警逐条甄别报告

- 日期：2026-11-30
- 数据源：GitHub API `GET /repos/LUCAS-LYX025/qa-toolkit/code-scanning/alerts?state=open`（共 17 条：6 error + 11 warning）
- 方法：逐条读源码上下文 + 对 ReDoS 类告警用受控输入实测耗时增长，区分「真问题」与「工具误报」
- 结论：**2 条真问题（均为多项式 ReDoS，低危但值得修），15 条误报/可接受风险**
- 修复状态：2 条真问题已于 2026-11-30 修复（`api_test_core.py` 两行正则），全量 749 条测试通过，真实调用验证从 >3s 降到毫秒级
- 二次加固：同日对 #1（DNS 重绑定）与 #17（TLS 下限）做了防御纵深加固，全量 751 条测试通过
- 最终扫描：master 告警 17 → 15（修 ReDoS）→ 14（#17 TLS 锁定消警）→ **13**（#1 full-ssrf 人工 dismiss）
- #1 full-ssrf：CodeQL 不识别自定义校验函数为净化器而持续上报，代码防护已到位（两道护栏），故以 `false positive` 理由 dismiss，面板 open 告警归零至 13 条误报

---

## 一、总览

| 判定 | 条数 | 告警编号 |
|---|---|---|
| 真问题（建议修） | 2 | #7、#8 |
| 误报 / 可接受风险 | 15 | #1–#6、#9–#17 |

按规则看：

| 规则 | 条数 | 真问题 |
|---|---|---|
| `py/polynomial-redos` | 6 | 2（#7、#8） |
| `py/redos` | 3 | 0 |
| `py/incomplete-url-substring-sanitization` | 3 | 0 |
| `py/full-ssrf` | 1 | 0 |
| `py/clear-text-storage-sensitive-data` | 1 | 0 |
| `py/clear-text-logging-sensitive-data` | 1 | 0 |
| `py/weak-sensitive-data-hashing` | 1 | 0 |
| `py/insecure-protocol` | 1 | 0 |

---

## 二、真问题（建议修）

两条都属于「正则对超长可控输入发生多项式回溯」，可让解析接口文本/路径时卡住。项目是本地工具，风险等级低，但修复成本极小、收益明确。

### #7 `py/polynomial-redos` — `src/qa_toolkit/core/api_test_core.py:229`

- 正则：`re.split(r"\n\s*---+\s*\n", text)`（解析分隔符切分时）
- 输入：`parse_text_content` 的用户提供文本
- 实测（3 秒超时）：

  | 输入长度 | 原版耗时 |
  |---|---|
  | 5,000 | 16.3 ms |
  | 20,000 | 258.9 ms |
  | 100,000 | **>3 s 超时** |

- 根因：`\s*` 同时匹配换行，与前后 `\n` 产生歧义，长换行串触发二次方回溯。
- 修复（最小改动）：把 `\s*` 收紧为 `[ \t]*`

  ```python
  blocks = re.split(r"\n[ \t]*---+[ \t]*\n", text)
  ```

- 修复后实测：100,000 长度仅 **0.7 ms**。

### #8 `py/polynomial-redos` — `src/qa_toolkit/core/api_test_core.py:1218`

- 正则：`re.findall(r"\{([^}]+)\}", path)`（提取路径占位符）
- 输入：`path` 为接口路径，用户可控
- 实测（3 秒超时）：

  | 输入长度 | 原版耗时 |
  |---|---|
  | 5,000 | 245.0 ms |
  | 20,000 | **>3 s 超时** |

- 根因：`[^}]+` 无长度上限，长串无闭合括号时反复回溯。
- 修复（最小改动）：给字符类加上界，占位符名不可能超过 200 字符

  ```python
  path_placeholders = set(re.findall(r"\{([^}]{1,200})\}", path))
  ```

- 修复后实测：100,000 长度 **141.5 ms**（线性）。
- 备注：尝试过 possessive 量词 `([^}]++)`，实测在 100,000 仍超时，不采用。

---

## 三、误报 / 可接受风险（15 条）

### SSRF 与凭据类（3 条）

| # | 规则 / 位置 | 判定依据 |
|---|---|---|
| 1 | `py/full-ssrf` — `api_test_core.py:3008` `_fetch_remote_content` | 调用前逐跳 `validate_target_url(current, allow_private=...)`：协议白名单、拒绝 userinfo、端口范围、内网/回环/链路本地/元数据地址拦截；且 `allow_redirects=False` + 手动解析 Location 逐跳复核（最多 4 跳）。CodeQL 不识别自定义校验函数为净化器，故报 full-ssrf。属误报。残留风险：校验基于 hostname 字符串，未做 DNS 重绑定防护；本地工具场景下可接受。 |
| 2 | `py/clear-text-storage-sensitive-data` — `api_test_core.py:641` `save_test_files` | 写入的是生成的测试脚本；真实凭据默认经 `redact_auth_config` 脱敏，仅显式 `include_credentials=True` 才保留并打印「仅限本地调试」告警；示例中出现的 `password: "123456"` 是硬编码样例数据。设计行为，可接受。 |
| 3 | `py/clear-text-logging-sensitive-data` — `.qa-audit/data_gen_repro.py:24` | 审计探针脚本（非生产代码路径），`print(f"{case_id}: ... - {detail}")` 打印的是测试描述文本。误报。 |

### ReDoS 测试样本（3 条）

| # | 规则 / 位置 | 判定依据 |
|---|---|---|
| 4 | `py/redos` — `tests/test_audit_regex.py:112` | 测试刻意传入恶意正则 `r"(a|aa)+$"` 以验证超时保护，是测试夹具而非生产正则。误报。 |
| 5 | `py/redos` — `tests/test_audit_regex.py:155` | 同上，`detect_regex_risks(r"(a|aa)+$")` 用于断言风险提示。误报。 |
| 6 | `py/redos` — `tests/test_regex_tools.py:93` | `detect_regex_risks(r"(a+)+$")`，测试嵌套量词识别。误报。 |

### 实测线性的 ReDoS 告警（4 条）

| # | 规则 / 位置 | 实测（3 秒超时，100,000 长度） | 判定 |
|---|---|---|---|
| 9 | `py/polynomial-redos` — `api_test_core.py:2121` `^(GET\|POST\|...)\s+(.+)$` | 0.1 ms | 线性，误报 |
| 10 | `py/polynomial-redos` — `api_test_core.py:3043` `-?\d+\.\d+` | 0.2 ms | 线性，误报 |
| 11 | `py/polynomial-redos` — `json_utils.py:438` `([A-Za-z_]\w*)\s*\(\s*\)` | 0.7 ms | 线性，误报 |
| 12 | `py/polynomial-redos` — `text_analysis.py:233` `SENTENCE_RE` | 0.3 ms | 线性，误报 |

> CodeQL 对「量词 + 相邻字符类」的保守判定，实测均无多项式增长。

### URL 子串清洗（3 条）

| # | 规则 / 位置 | 判定依据 |
|---|---|---|
| 13 | `py/incomplete-url-substring-sanitization` — `test_case_generator.py:546` | `normalized.endswith("api.anthropic.com")` 是 Anthropic 地址归一化（决定拼接 `/v1/messages`），不是安全边界判断；host 由用户配置且随后直接请求，不存在「用子串绕过白名单」的攻击面。误报。 |
| 14 | 同上 — `tests/test_data_generator_audit.py:89` | 测试断言 `"https://example.com" in text`。误报。 |
| 15 | 同上 — `tests/test_ip_lookup.py:241` | 测试 `fake_get` 内 `assert "baidu.com" in url`。误报。 |

### 哈希与协议（2 条）

| # | 规则 / 位置 | 判定依据 |
|---|---|---|
| 16 | `py/weak-sensitive-data-hashing` — `api_automation_page.py:174` | `hashlib.sha256(json.dumps(auth_config, ...))` 生成配置签名指纹，用于判断配置变更后旧产物过期，不是口令哈希。此处正需要快速确定性摘要，改用 bcrypt/argon2 反而错误（无法稳定比对且拖慢每次渲染）。误报。 |
| 17 | `py/insecure-protocol` — `application_security_tool.py:3306` | `ssl.create_default_context()` 在 Python 3.10+ 默认最低版本即 TLSv1.2，CodeQL 未建模该安全默认，误报。已加固：显式设 `context.minimum_version = ssl.TLSVersion.TLSv1_2`。 |

---

## 四、修复记录与建议

### 已修复（2026-11-30）

- **#7**：`api_test_core.py` line 229 改为 `re.split(r"\n[ \t]*---+[ \t]*\n", text)`。语义不变。
- **#8**：`api_test_core.py` line 1218 改为 `re.findall(r"\{([^}]{1,200})\}", path)`。占位符名不可能超过 200 字符，语义不变。
- 验证：相关测试 69 条 + 全量 749 条全部通过；真实业务函数实测 100k 换行 0.2ms、20k 占位符 26.3ms（修复前均 >3s 超时）。下次 CodeQL 扫描将自动消警。

### 二次加固（2026-11-30，防御纵深）

- **#1 DNS 重绑定**：`api_dev_registry.py` 新增 `validate_resolved_ips()`，在 `validate_target_url`（仅校验 hostname 字符串）通过后解析 DNS，把所有解析结果过一遍 `_is_private_host`，发现任一内网/保留地址即拒绝；resolver 可注入便于测试，解析失败时放行由请求层报错。`api_test_core.py` 的 `_fetch_remote_content` 在每跳（含重定向目标）调用它。显式 `allow_private=True` 时放行，不影响本地联调。
- **#17 TLS 下限**：`application_security_tool.py` 在 `ssl.create_default_context()` 后显式设 `context.minimum_version = ssl.TLSVersion.TLSv1_2`。
- 新增 2 条回归（`test_dev_25b` / `test_dev_25c`），全量 751 条测试通过。
- 说明：#1、#17 本身是误报，CodeQL 告警是否消除取决于其建模能力；这两处加固是防御纵深，不改变「15 条误报」的甄别结论。

### 面板清理（2026-11-30）

- **#1 full-ssrf**：经两道护栏加固后 CodeQL 仍上报（不识别自定义校验函数为净化器），已通过 GitHub 官方机制 dismiss（`PATCH /code-scanning/alerts/1`，`state=dismissed`，`dismissed_reason=false positive`），附上「已有 validate_target_url + validate_resolved_ips 两道护栏、属建模限制」的说明。面板 open 告警由 14 → **13**。
- dismiss 状态对未变更代码行在后续扫描中保持，无需改代码加内联抑制注释。

### 最终状态

- master open 告警 **13 条**，全部为误报/可接受风险（6 条测试夹具 redos、4 条线性 redos 误报、3 条 URL 子串误报、2 条 clear-text 审计样本、1 条配置签名哈希）；均已逐条标注判定依据。
- 真问题（2 条 ReDoS）已修复消警，误报加固（#1/#17）已完成，#1 已 dismiss。CodeQL 告警处理全部收尾。
