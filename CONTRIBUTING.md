# Contributing to QA Toolkit

[简体中文](docs/contributing.zh-CN.md) · **English**

Thanks for helping out. Bug reports, docs, translations, tests and code are all welcome. By taking part, you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Before you start

- **Bugs and feature requests**: use [GitHub Issues](https://github.com/LUCAS-LYX025/qa-toolkit/issues). Describe the tool/page involved, your OS and browser, and the steps to reproduce.
- **Security issues**: do **not** open a public issue. Report privately through the repository's **Security** tab as described in [SECURITY.md](SECURITY.md).
- **Larger changes** (new tools, data schemas, public workflows): open an issue first to describe the user problem and your approach, and agree on the direction before sending a pull request.
- **Usage boundaries**: this is a QA toolkit that includes security testing modules. Contributions must keep the "authorized targets only" guardrails intact — never weaken SSRF / private-target protections or add code that scans systems without consent.

## Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python3 -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

The app runs at `http://localhost:8501`. Some tools need extra system packages (Tesseract, Poppler, libgl) or model API keys — see [MANUAL.md](MANUAL.md) and [DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md](DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md) for details.

## Making a change

1. Fork the repo and create a short-lived branch from the latest `master`.
2. Keep changes focused. Add or update tests for any behavior change.
3. Run the checks relevant to your change (see below).
4. Open a pull request explaining **what changed**, **why**, and **how you verified it**. List the platforms you actually tested.
5. Never commit logs, screenshots, databases, tokens, `.streamlit/secrets.toml`, `.venv/`, or other local artifacts.

### Checks

```bash
pytest                                  # full suite (~1415 cases)
pytest tests/test_data_generator.py -v  # a single file
```

If pytest fails with `FileExistsError` on a `pytest-of-*` temp directory, pass an isolated temp root:

```bash
pytest --basetemp=/tmp/qa-pytest-<your-name>
```

Browser end-to-end regressions use a separate Playwright project maintained locally by the maintainers (35 test files); it is not included in this repository. The E2E app must be launched with the repository `.venv` (Streamlit 1.65 is pinned in `pyproject.toml`): with an older system Python/Streamlit, selectbox selectors such as `input[aria-label="导出数据源"]` silently match no nodes and look like product regressions. Public contributors use the full `pytest` suite as the acceptance gate. If an E2E scenario needs verification, describe it in an Issue and the maintainers will run it.

### Where things live

| Goal | Start here |
| --- | --- |
| Add a tool | page modules under `src/qa_toolkit/ui/pages/` and `config/tool_routes.py` |
| Add a language | `src/qa_toolkit/config/locales/*.json` — add entries as "Chinese source text → translation" |
| Change prompts | `src/qa_toolkit/config/prompts/*.yaml` — edits take effect immediately, no code change needed (see [prompt configuration](docs/prompt-configuration.md)) |
| Add a verification workflow | `src/qa_toolkit/core/workflow_registry.py` |
| Change shared parsing / audit logic | `src/qa_toolkit/core/` (keep the existing SSRF / input-validation guardrails) |
| Full manual | [MANUAL.md](MANUAL.md) |

## Docs and translations

Keep the Chinese and English READMEs in sync, and keep the language links at the top of each page. When adding a doc, add a matching translation where one exists (for example `docs/security.zh-CN.md` alongside `SECURITY.md`).

**Checklist for every feature / benchmark round** (a tool-table edit alone is not enough):

1. README in both languages: News, 17-tool table, capability table, "compared with open-source projects" + "how to choose", roadmap entry, and the test-count badge/text.
2. In-app docs: `src/qa_toolkit/support/documentation.py` plus all four `src/qa_toolkit/config/locales/*.json` — both usage notes and caveats.
3. `MANUAL.md`, both `docs/SCREENSHOTS*.md`: add a short note if the animation does not show the new controls, and say where to click. Put numbered subsections inside their own chapter (e.g. `6.6` under chapter 6, before chapter 7) — don't append them after "About the demos".
4. `DESIGN.md`: record the decision and the trade-off, including what you deliberately did **not** build.
5. `SECURITY.md` / `docs/security.zh-CN.md`: document new input surfaces and their limits.
6. Extend `tests/test_docs_consistency.py`, `tests/test_tool_docs_consistency.py` and `tests/test_demo_docs.py`; run `pytest tests/test_docs_consistency.py tests/test_tool_docs_consistency.py tests/test_demo_docs.py` before opening a PR.

For UI strings, edit `src/qa_toolkit/config/locales/{zh-CN,zh-TW,en-US,ko-KR}.json`. The key is always the **Simplified Chinese source string** — add the new key to `zh-CN.json` first, then translate it into the other three files. Missing translations are not an error: `t()` falls back to the Chinese source, so the UI keeps working while translations catch up. PRs that only add or fix translations are very welcome; please keep the key text byte-for-byte identical to the string used in code.

## Demo assets

A short animation explains a feature faster than a paragraph, but a single full-screen screenshot usually leaves people asking "so what do I click?". When you add a tool, or change an existing flow, please include demo material and add it to [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md) and its [中文版](docs/SCREENSHOTS.zh-CN.md).

**Every demo entry answers three questions**

| Section | What to write | Common mistake |
| --- | --- | --- |
| **What it does** | The concrete problem this solves | Restating the tool name |
| **How to use it** | Numbered steps, from "click here" to "the result shows up there", with key options explained | Stopping at "click Run" |
| **What to look at** | Which numbers or columns matter in the result, plus pitfalls | Just saying "check the result" |

**Animation requirements**

- WebP, 3–8 frames, one loop in 5–13 seconds, infinite loop, no audio, under 300 KB per file.
- Viewport width 1180px. The sidebar starts collapsed, so confirm it is closed before capturing; hide the top toolbar and the floating quick-actions button, leaving only the working area.
- Each frame should be a distinct state change (filled in → clicked → result). Keep the pixel difference between adjacent frames above ~2%, otherwise playback looks frozen.
- Mark the click target with an orange ring. It is a post-processing annotation, not part of the UI.

**Where assets live**

| Kind | Location |
| --- | --- |
| Animations | `docs/images/demo-*.webp` |
| Static screenshots | `assets/images/screenshots/*.png` |
| Written entries | [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md) / [docs/SCREENSHOTS.zh-CN.md](docs/SCREENSHOTS.zh-CN.md) |

**How to capture**

Start the app locally, drive Chrome with Playwright to capture each step, then compose with Pillow:

```python
from PIL import Image

frames = [Image.open(p).convert("RGB") for p in ordered_shots]
frames[0].save(
    "docs/images/demo-xxx.webp",
    save_all=True,
    append_images=frames[1:],
    duration=[1500, 900, 2800],   # milliseconds; length must equal frame count
    loop=0,
    quality=82,
    method=6,
)
```

Two things worth checking afterwards:

- Run a frame-difference check. If two adjacent frames differ by less than ~2%, they are effectively the same picture — drop one or re-capture at a different scroll position.
- Never include real business data, internal hostnames, or credentials. Use built-in samples or locally generated fake data.

## License

QA Toolkit is released under the [MIT License](LICENSE). By contributing, you agree that your contributions are licensed under the same terms. Third-party dependencies keep their own licenses.
