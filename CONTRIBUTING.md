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
pytest                                  # full suite (~851 cases)
pytest tests/test_data_generator.py -v  # a single file
```

If pytest fails with `FileExistsError` on a `pytest-of-*` temp directory, pass an isolated temp root:

```bash
pytest --basetemp=/tmp/qa-pytest-<your-name>
```

Browser end-to-end regressions live in `~/e2e-lab/qatoolkit/` (20 test files) and use a separate Playwright setup.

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

For UI strings, edit `src/qa_toolkit/config/locales/{zh-CN,zh-TW,en-US,ko-KR}.json`. The key is always the **Simplified Chinese source string** — add the new key to `zh-CN.json` first, then translate it into the other three files. Missing translations are not an error: `t()` falls back to the Chinese source, so the UI keeps working while translations catch up. PRs that only add or fix translations are very welcome; please keep the key text byte-for-byte identical to the string used in code.

## License

QA Toolkit is released under the [MIT License](LICENSE). By contributing, you agree that your contributions are licensed under the same terms. Third-party dependencies keep their own licenses.
