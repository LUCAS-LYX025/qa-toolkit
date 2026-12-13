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
pytest                                  # 全量(约 1413 条)
pytest tests/test_data_generator.py -v  # 单个文件
```

若 pytest 因 `pytest-of-*` 临时目录残留报 `FileExistsError`,指定独立临时目录:

```bash
pytest --basetemp=/tmp/qa-pytest-<your-name>
```

浏览器端到端回归使用维护者本地的独立 Playwright 工程（35 个用例文件），未随仓库发布。被测应用必须用仓库 `.venv` 启动（`pyproject.toml` 固定 Streamlit 1.65）：若用系统 Python 的旧版 Streamlit，selectbox 选择器（如 `input[aria-label="导出数据源"]`）会静默匹配不到节点，看起来像产品回归，实为环境错配。公开贡献者以 `pytest` 全量测试为验收标准；如需 E2E 验证，请在 Issue 中说明场景，由维护者执行。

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

**每轮功能/对标改动都要过一遍的清单**（只改工具表格不够）：

1. 中英 README：News、17 个工具表、能力对比表、「对照知名开源项目」+「怎么选」、路线图，以及测试条数徽章与正文口径。
2. 工具内说明：`src/qa_toolkit/support/documentation.py` 与四语 `src/qa_toolkit/config/locales/*.json`，使用说明和注意事项都要更新。
3. `MANUAL.md` 与中英 `docs/SCREENSHOTS*.md`：动图没覆盖的新控件，补一句「在哪点」，别让读者找。编号小节要放回自己的章节（例如 `6.6` 放在第六章、第七章之前），不要追加到「演示说明」后面。
4. `DESIGN.md`：写清取舍，包括**明确不做**什么。
5. `SECURITY.md` / `docs/security.zh-CN.md`：新增输入面写清边界与尚未实现的护栏。
6. 扩展 `tests/test_docs_consistency.py`、`tests/test_tool_docs_consistency.py`、`tests/test_demo_docs.py`，开 PR 前跑 `pytest tests/test_docs_consistency.py tests/test_tool_docs_consistency.py tests/test_demo_docs.py`。

## 演示素材规范

功能演示比纯文字更有说服力,但随手截一张整屏往往说不清「怎么用」。新增工具、或已有流程有变化时,建议一并补演示素材,并写进 [界面与功能演示](SCREENSHOTS.zh-CN.md) 和 [English version](SCREENSHOTS.md)。

**每个演示条目写清三件事**

| 段落 | 写什么 | 常见毛病 |
| --- | --- | --- |
| **做什么** | 这个功能解决什么具体问题 | 复述工具名,比如「这是正则测试工具」 |
| **怎么用** | 编号步骤,从「点哪里」写到「结果在哪看」,关键参数说明含义 | 只写「点击运行」,不说点了之后看哪 |
| **看什么** | 结果页该盯哪几个数字、哪一列,以及容易误判的地方 | 只说「查看结果」 |

**动图要求**

- WebP 动画,3–8 帧,一轮 5–13 秒,无限循环,无音频,单张控制在 300 KB 以内。
- 视口宽 1180px。侧栏默认收起,截图前确认它是收起的;再隐藏顶栏和右下角「⚡ 快捷操作」浮标,只留功能区。
- 每帧对应一个明确的状态变化(填完 → 点按钮 → 出结果)。相邻帧的画面差异别低于 2%,否则播放时像卡住。
- 点击位置用橙色圆环标出,观众才知道该看哪里;圆环是后期标注,不是界面元素。

**素材放到哪**

| 类型 | 位置 |
| --- | --- |
| 动图 | `docs/images/demo-*.webp` |
| 静态截图 | `assets/images/screenshots/*.png` |
| 条目正文 | [`docs/SCREENSHOTS.zh-CN.md`](SCREENSHOTS.zh-CN.md) / [`docs/SCREENSHOTS.md`](SCREENSHOTS.md) |

**采集方式**

本地起服务后用 Playwright 驱动 Chrome 按步骤截图,再用 Pillow 合成:

```python
from PIL import Image

frames = [Image.open(p).convert("RGB") for p in ordered_shots]
frames[0].save(
    "docs/images/demo-xxx.webp",
    save_all=True,
    append_images=frames[1:],
    duration=[1500, 900, 2800],   # 毫秒,长度必须等于帧数
    loop=0,
    quality=82,
    method=6,
)
```

两点提醒:

- 合成完做一次帧差异自检。用 Pillow 求相邻帧像素差,若某对差异低于 2%,说明那两帧几乎是同一画面,删掉或换个滚动位置重截。
- 截图里不要出现真实业务数据、内网地址、个人凭据。用工具内置示例或本地生成的假数据。

## 许可

QA Toolkit 采用 [MIT License](../LICENSE) 发布。你的贡献视为同意使用相同许可。第三方依赖保留各自许可证。
