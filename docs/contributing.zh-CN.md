# 参与 QA Toolkit 贡献

[简体中文] · [English](../CONTRIBUTING.md)

欢迎参与贡献,Issue、文档、翻译、测试、代码都接受。参与即表示你同意遵守[行为准则](../CODE_OF_CONDUCT.md)。

## 开始前

- **缺陷与功能建议**:用 [GitHub Issues](https://github.com/LUCAS-LYX025/qa-toolkit/issues),说明涉及的工具/页面、系统与浏览器、复现步骤。
- **安全问题**:**不要**发公开 Issue,按 [SECURITY.md](../SECURITY.md) 通过仓库 **Security** 页私密报告。
- **较大改动**(新工具、数据结构、公共工作流):先开 Issue 说明用户问题与思路,对齐方向再提 PR。
- **使用边界**:本项目含安全测试模块,贡献时必须保留「仅用于授权目标」的护栏——不要削弱 SSRF / 内网目标防护,不要加入未经授权扫描他人系统的代码。

## 本地启动

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python3 -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

应用运行在 `http://localhost:8501`。部分工具需要额外系统依赖(Tesseract、Poppler、libgl)或模型 API Key,详见 [MANUAL.md](../MANUAL.md) 与 [DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md](../DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md)。

## 提交改动

1. Fork 仓库,从最新 `master` 建短期分支。
2. 改动保持聚焦,行为变更请同步增补测试。
3. 跑相关检查(见下)。
4. 发起 Pull Request,说明**改了什么**、**为什么**、**如何验证**,并列出实际验证过的平台。
5. 不要提交日志、截图、数据库、Token、`.streamlit/secrets.toml`、`.venv/` 等本地产物。

### 检查命令

```bash
pytest                                  # 全量(约 882 条)
pytest tests/test_data_generator.py -v  # 单个文件
```

若 pytest 因 `pytest-of-*` 临时目录残留报 `FileExistsError`,指定独立临时目录:

```bash
pytest --basetemp=/tmp/qa-pytest-<your-name>
```

浏览器端到端回归在 `~/e2e-lab/qatoolkit/`(20 个用例文件),使用独立的 Playwright 环境。

### 代码位置

| 想做什么 | 从哪开始 |
| --- | --- |
| 加工具 | `src/qa_toolkit/ui/pages/` 下的页面模块与 `config/tool_routes.py` |
| 加语言 | `src/qa_toolkit/config/locales/*.json`,按「中文原文 → 译文」补词条 |
| 改提示词 | `src/qa_toolkit/config/prompts/*.yaml`,改完即生效、无需改代码(见 [提示词配置说明](prompt-configuration.md)) |
| 加验收工作流 | `src/qa_toolkit/core/workflow_registry.py` |
| 改公共解析 / 审计逻辑 | `src/qa_toolkit/core/`(保留现有 SSRF / 输入校验护栏) |
| 完整操作手册 | [MANUAL.md](../MANUAL.md) |

## 文档与翻译

保持中英 README 同步,每页顶部保留语言互链。新增文档时,有对应译文的一并维护(如 `SECURITY.md` 对应 `docs/security.zh-CN.md`)。

## 许可

QA Toolkit 采用 [MIT License](../LICENSE) 发布。你的贡献视为同意使用相同许可。第三方依赖保留各自许可证。
