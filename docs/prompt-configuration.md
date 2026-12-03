# 提示词（Prompt）配置化说明

测试用例生成器的提示词不再写死在 Python 代码里，而是集中放在
`src/qa_toolkit/config/prompts/test_case_generation.yaml`。**改提示词只需改这个 YAML 文件，
不用改代码、不用重新发包、不用重启应用**，下次调用即生效。

## 改什么

YAML 里四块内容：

| 段 | 作用 |
|---|---|
| `style_instructions` | 四种用例风格（标准/详细/简洁/BDD）的中英文说明 |
| `language_instructions` | 中文 / 英文 / 中英混合的输出语言指令 |
| `coverage_focus_options` | 覆盖维度的说明文案（同时用于界面选项与提示词） |
| `templates` | 中英两套完整提示词模板（`en` / `zh`） |

模板占位符：`{requirement}` 需求、`{style}` 风格指令、`{target_case_count}` 目标用例数、
`{focus_text}` 覆盖维度、`{id_prefix}` 用例 ID 前缀、`{language_instruction}` 语言指令、
`{case_style}` 风格名、`{template_params_text}` 模板参数附加约束。JSON 示例里的 `{{` `}}` 是转义，渲染后变成字面 `{` `}`，**不要改**。

## 不 YAML 也能加约束：模板参数

借鉴 gotests 的 `-template_params`，界面「生成配置」tab 提供「模板参数（JSON，可选）」：

```json
{"行业": "电商", "断言风格": "给出可核对的数字"}
```

参数会渲染到 `template_params_text` 段落，作为附加要求进入提示词。规则：

- 只能在本次生成生效，异常路径也会清空，不会串到下一批；
- 键名不能覆盖 `requirement` / `style` 等内置占位符；
- 最多 20 项、单值 500 字符、键名 50 字符；
- 非法 JSON 或保留键会直接报错，不会静默忽略。

这套机制适合「换个行业、换个断言粒度」这类轻量调整；要长期改提示词结构，仍然改 YAML。

## 为什么改完即时生效

`config/prompt_registry.py` 用「文件签名（mtime + size）作为 LRU 缓存键」：
文件没变直接命中缓存（快），文件一改签名变化，缓存自动失效并重新读取（热更新）。
路径基于模块自身位置解析，不依赖启动目录，Streamlit Cloud 与 Docker 部署都能正确加载。

万一 YAML 被误删或写坏，模块会自动回退到内置默认配置，工具不会整体不可用——
但正常情况下请只维护 YAML，内置值仅作最后防线。

## 验证

改完 YAML 跑一遍：

```bash
.venv/bin/pytest -q tests/test_prompt_registry.py
```

这组测试覆盖加载、热更新、缓存、兜底，以及「72 种语言/风格/维度组合的提示词与基线逐字节一致」。
