# 安全问题报告

**简体中文** · [English](../SECURITY.md)

## 如何报告

涉及凭据泄露、权限绕过、任意代码执行，或安全测试工具本身漏洞的问题，不要在公开 Issue 或 Discussions 里披露可利用的细节。

请通过 GitHub 私密漏洞报告提交：打开仓库的 **Security** 页，点击 **Report a vulnerability**（[直接打开](https://github.com/LUCAS-LYX025/qa-toolkit/security/advisories/new)）。无法使用 GitHub 时，通过仓库私信联系维护者。

报告中请提供：受影响的版本或 commit、操作系统、运行方式（本地源码 / Docker 镜像 / Streamlit Cloud）、最小复现步骤、影响范围，以及脱敏后的日志。请在自己控制的隔离环境中验证，不要访问他人的机器、工作区或数据，不要上传真实令牌、密码、数据库或完整会话。

## 处理方式

维护者确认影响后，在私密分支修复，并运行相关回归——目前是 1175 条 `pytest` 用例，加上关键流程的浏览器端到端检查。修复随正式版本发布后，再公开影响范围和升级说明。本文档不承诺响应时限，也不承诺旧版本的长期支持。

## 部署建议

这是一个本地优先的 Streamlit 应用，没有后端服务：

- 在本地或从发布的 Docker 镜像运行，没有账号体系和服务端存储。
- API Key 放在 `.streamlit/secrets.toml`（本地）或 Streamlit Cloud 后台——绝不写进代码或公开仓库。仓库里只有 `secrets.toml.example` 模板。
- 云端体验版使用临时实例，不要上传敏感数据，跑完记得下载产物。
- 安全测试工具（API 基线、移动端包静态扫描、Web 扫描）是基线自查工具，只对已授权目标使用；自动化扫描替代不了人工安全测试。
- AI 生成的用例是初稿，业务规则和边界条件要自己过一遍；Streamlit 里压测别一上来就开大并发，先小规模验证。
- 模板参数与回放噪声字段都是纯声明式数据：前者只作为提示词文本注入、不执行代码，后者只影响响应比对、不额外发请求。两者都走白名单校验（保留键拒绝、正则限长 128 字符），不会成为代码执行入口。
- 报告 zip 反向渲染（`report-from-zip`）只在内存读取 `results.json` 与 trace，带体积/数量护栏，不解压到磁盘；`--anonymize` 的映射写在 zip 外、权限 600，匿名包不打原始 trace 附件，避免真实用例名绕过脱敏。
- 用户配置层 `workspace/settings.json` 只覆盖已知键、未知键告警忽略；写入走临时文件 + 原子替换，旧文件先备份，权限收紧到仅属主可读。
- iframe 高度自适应必须与内容区而非 iframe 自身高度绑定：issue #598 中侧栏作者卡用 `documentElement.scrollHeight` + `ResizeObserver` 形成正反馈，iframe 高度涨到数万像素，把功能按钮顶出视口，表现为"点了没反应"。现已改为只量内容区、加硬上限与幂等保护；图片工具的交互裁剪也默认收起（改数值微调）。这属于可用性风险，不涉及数据外发或代码执行。
- BI 计算指标走递归 AST 白名单：只接受字段名、数字与 `+ - * / ()`，拒绝函数调用、属性访问、下标、布尔与条件表达式；除零记 `NaN`，不使用 `eval`，也不引入新运行时。日志的 gzip/zip 导入只用标准库，不下载远程内容、不把压缩包解压到磁盘；但**目前没有解压后体积上限**，只导入可信来源并检查文件大小。
- 文本对比的 ZIP 文件视图是另一条受控路径：最多 100 个文件、单文件 200 KB、总解压 2 MB，路径穿越、盘符、符号链接与加密条目会被跳过；glob 过滤模式限长 200 字符。JSON 结构差异在解析失败、文本过大或节点/层级超预算时回退到行级/词级对比，不会在没解析成功时宣称语义等价。行内词级高亮与并排 HTML 在渲染前转义所有动态文本，粘贴进来的脚本只会显示为文本。
- 字数统计的可读性计算完全本地且有界：音节统计只保留 ASCII `a-z`，单个 token 截断到 64 字符，不对输入做任何求值；非英文文本会明确标记评分不可用，不会给出误导性的年级数。社交渠道检查只按 Unicode 字符数本地估算，X 与短信对中日韩文字实际按更重权重计费，所以「可发布」只是估算，不能当成平台承诺。文本不上传，也不调用任何外部接口。

## 依赖审计记录

依赖按 `requirements-core.txt` / `requirements-ui.txt` / `requirements.txt` 三层管理，`pyproject.toml` 的默认依赖与 `ui` / `dev` extras 与清单保持一致。除 `Pillow` / `regex` 用最低版本约束（`>=`）外都锁定精确版本。Streamlit 技术栈固定为 `streamlit==1.65.0`、`pandas==2.3.3`、`numpy==2.2.6`、`pyarrow==25.0.1`，既避开组件与表格的兼容问题，也覆盖已公开安全公告的修复版本。

2026-12-02 处理了 26 条 Dependabot 告警：8 个仍在清单里的包升到各自告警的最高 patched 版本（`requests` / `urllib3` / `cryptography` / `pycryptodome` / `streamlit` / `pyarrow` / `pymysql` / `pytest`），另 2 个告警对应的包（`mysql-connector-python` / `tqdm`）此前已从清单移除。`tests/test_engineering_baseline.py` 的 `SECURITY_VERSION_FLOORS` 锁住版本下限，防止降级重新引入漏洞；`.github/dependabot.yml` 每周自动为依赖与 GitHub Actions 升级开 PR。

每个工具都做过独立审计，覆盖正确性、安全、健壮性、易用性与拓展性（ReDoS、超时保护、Unicode 正确性、敏感字段脱敏等）。发现的问题与修复记录见 [QA_AUDIT_REPORT.md](../QA_AUDIT_REPORT.md)。

每次发版前重新运行依赖审计（通告数据会随时间变化），并确保全部测试通过后才打 tag。
