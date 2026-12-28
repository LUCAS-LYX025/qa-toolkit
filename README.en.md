[简体中文](README.md) · **English**

> **Docs: [Full manual](MANUAL.md) · [Cloud deployment guide](DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md) · [Live demo](https://lucas-testtool-online.streamlit.app/)**

<div align="center">

<img src="assets/images/qa_toolkit_logo_skills.webp" alt="QA Toolkit logo — a circuit brain ringed with QA skills: security, performance, API, data, debugging, automation" width="110" />

# QA Toolkit

<div align="center">

[![Stars](https://img.shields.io/github/stars/LUCAS-LYX025/qa-toolkit?style=flat-square)](https://github.com/LUCAS-LYX025/qa-toolkit/stargazers)
[![Downloads](https://img.shields.io/github/downloads/LUCAS-LYX025/qa-toolkit/total?style=flat-square)](https://github.com/LUCAS-LYX025/qa-toolkit/releases)
[![Release](https://img.shields.io/github/v/release/LUCAS-LYX025/qa-toolkit?style=flat-square)](https://github.com/LUCAS-LYX025/qa-toolkit/releases/latest)
[![Last commit](https://img.shields.io/github/last-commit/LUCAS-LYX025/qa-toolkit?style=flat-square)](https://github.com/LUCAS-LYX025/qa-toolkit/commits/master)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

</div>

## 17 testing tools in one local app

**A script solves one task. QA Toolkit takes a task from data creation through execution to verified, signed-off delivery.**

**Runs locally · Deployable to the cloud · Four UI languages · 17 tools out of the box**

> **📢 News · v1.7.9**: Dependency upkeep — plotly 7.3.0 and openai 3.76.1 bumped; python-dateutil and reportlab stay pinned due to conflicts with the holidays / streamlit locks (#646). All 1417 tests pass. See [Release Notes](https://github.com/LUCAS-LYX025/qa-toolkit/releases/tag/v1.7.9).
>
> Usage details: [MANUAL.md](MANUAL.md). UI and feature demos: [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md).

<img src="docs/images/demo-navigate-en.webp" alt="QA Toolkit demo: browse all 17 tools and switch into one" width="100%" />

Built in: data generation · test cases · API automation · performance testing · security baseline · log analysis · text diff · encryption · image processing and more

<div align="left">

**Run from source**

```sh
git clone https://github.com/LUCAS-LYX025/qa-toolkit.git
cd qa-toolkit
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

On Windows, replace `source .venv/bin/activate` with `.venv\Scripts\activate` (PowerShell: `.venv\Scripts\Activate.ps1`).

Python 3.10+ is recommended for source setup. Streamlit is pinned to 1.65.0, pandas to 2.3.3, numpy to 2.2.6 and pyarrow to 25.0.1 — pinned both to avoid component compatibility issues and to cover the patched releases of known advisories. Cloning requires [Git](https://git-scm.com/downloads). Dependencies are layered: `requirements-core.txt` for CLI only, `requirements-ui.txt` for the UI and tool pages, `requirements.txt` for everything; `pip install .` / `pip install ".[ui]"` also works and exposes the `qa-toolkit` command. See [Installation and dependency layers](#installation-and-dependency-layers).

</div>

**[Live demo](https://lucas-testtool-online.streamlit.app/)** | [Manual](MANUAL.md) | [Deployment guide](DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md) | [Releases](https://github.com/LUCAS-LYX025/qa-toolkit/releases) | [Issues](https://github.com/LUCAS-LYX025/qa-toolkit/issues)

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.65.0-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![tools](https://img.shields.io/badge/tools-17-4CAF50)](#17-tools-by-scenario)
[![tests](https://img.shields.io/badge/tests-1417%20passed-blue)](#tests)

</div>

---

## What QA Toolkit can do for you

| | |
| --- | --- |
| **Create realistic data before integration** | Set a seed to generate reproducible user, order and address records, with boundary and invalid values included. Export CSV / JSON straight into your API. |
| **Turn a requirements doc into a test-case draft** | Paste text or upload a prototype screenshot, extract text with OCR, let the requirement assistant fill in coverage dimensions, then pick a model to generate an Excel draft. |
| **Get a sign-off on supported results** | Runs on supported pages attach a verification workflow in Run History. The machine checks what it can, a person confirms the semantic items, and it is clear who delivered what. |

## Core ideas

<table>
<tr>
<td width="33%" valign="top">

**🔀 Grouped by scenario**

**17 tools grouped by the job, so you stop opening tabs.**

- Pick a tool on the left, work on the right, download the result
- Data, test cases, APIs, logs, security, text and misc tasks all covered
- Every tool page ships with docs; a few pages also offer run history and verification

</td>
<td width="33%" valign="top">

**🛡️ Verification loop**

**A result is not a delivery until it is signed off.**

- Set acceptance criteria before work starts; the machine checks each item
- Semantic items are marked for human confirmation, with the signer responsible
- Verification, sign-off and revocation all go to an audit log
- Changed artifacts are flagged for re-verification instead of silently staying signed

</td>
<td width="33%" valign="top">

**🌐 Ready to use**

**One command locally, one link in the cloud.**

- Four UI languages, automatic first-visit detection, manual switch anytime
- Cloud instance wakes up every 6 hours, so it won't stay asleep
- Secrets stay in Streamlit Secrets, never in the repo

</td>
</tr>
</table>

## Quick start

> A personal tool, ready out of the box. AI features need your own API key; the rest work without one.

Clone the repo, create a virtual environment, install dependencies, then start:

```bash
git clone https://github.com/LUCAS-LYX025/qa-toolkit.git
cd qa-toolkit
python3 -m venv .venv
source .venv/bin/activate          # Windows: see table above
python3 -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

Open `http://localhost:8501`. The tool switcher is on the left, starting at the home page.

### Installation and dependency layers

The full list drops 13 packages with zero source references (~583 MB) and is split by purpose:

```bash
# UI + 17 tools + CLI + tests (the original flow, unchanged)
python3 -m pip install -r requirements.txt

# CLI-only / CI container: no Streamlit or data stack, ~74 MB measured
python3 -m pip install -r requirements-core.txt
python3 -m pip install -e . --no-deps      # exposes the qa-toolkit command
qa-toolkit --help

# Equivalent packaged installs
python3 -m pip install .            # CLI core only
python3 -m pip install ".[ui]"      # plus the UI
```

`pyproject.toml` provides the `qa-toolkit` console script and package data (viewer HTML, i18n locales, prompt YAML); the Dockerfile runs `pip install --no-deps .` so the package is actually installed in the image. Excel import/template are optional and load pandas lazily, keeping it out of the CLI core. `tests.yml` runs the full pytest suite on PRs, `codeql.yml` scans both Python and JavaScript/TypeScript, and `.github/dependabot.yml` opens weekly update PRs for dependencies and Actions. The container image is split into `ui` (Streamlit) and `cli` (command line only, no UI stack / OCR / assets) build targets — see the Docker section below.

**Want AI-generated cases?** Add a key for any supported model in `.streamlit/secrets.toml` (Qwen / Ernie Bot / Spark / ChatGLM) and pick the model in the UI. See `.streamlit/secrets.toml.example` for the template; real keys never enter the repo.

<details>
<summary><b>Try the live demo</b></summary>

Open [https://lucas-testtool-online.streamlit.app/](https://lucas-testtool-online.streamlit.app/) — no setup needed. Cloud instances are ephemeral and files in `workspace/` are not kept long term, so download your results.

</details>

<details>
<summary><b>One-line start with Docker (no Python setup)</b></summary>

The image is published on GHCR and publicly pullable:

```bash
# UI image (default target: ui)
docker run -d -p 8501:8501 \
  --name qa-toolkit \
  ghcr.io/lucas-lyx025/qa-toolkit:latest

# CLI-only image (no Streamlit / OCR / assets, much smaller)
docker run --rm -v "$PWD:/data" \
  ghcr.io/lucas-lyx025/qa-toolkit:latest-cli --help
```

Open `http://localhost:8501`. The UI image bundles OCR (tesseract) and runs as a non-root user with a health check; the CLI image carries only the API-automation execution chain, which fits CI jobs and local scripts. To pin a version, replace `latest` with `v1.7.9` (the CLI image uses `v1.7.9-cli`). Build both targets locally:

```bash
docker build --target ui  -t qa-toolkit:ui  .
docker build --target cli -t qa-toolkit:cli .
```

Inside the container, `QA_TOOLKIT_ROOT=/app` keeps runtime directories under writable `/app`; mount a host directory at `/app/workspace` to persist results.

</details>

<details>
<summary><b>Need OCR for requirement screenshots?</b></summary>

Install tesseract at the system level:

```bash
# macOS
brew install tesseract tesseract-lang

# Ubuntu / Debian
sudo apt install tesseract-ocr tesseract-ocr-chi-sim
```

Once installed the page shows "OCR ready". The other tools work fine without it.

</details>

<details>
<summary><b>Deploy to Streamlit Community Cloud</b></summary>

The repo root already has the three deployment files: `streamlit_app.py`, `requirements.txt` and `packages.txt`.

| Setting | Value |
| --- | --- |
| Main file path | `streamlit_app.py` |
| Python version | `3.12` |
| System dependencies | `packages.txt` (tesseract-ocr, Chinese language pack, poppler, libgl1) |

Cloud has no Docker / ADB / emulator, so MobSF works in remote-service mode only (address and key in Secrets). Upload and message size limits are set to 200MB. See the [deployment guide](DEPLOY_STREAMLIT_COMMUNITY_CLOUD.md) for full steps and troubleshooting.

</details>

## Why QA Toolkit

Giving everyone a digital tool is only the first step. **Making its output trustworthy, reusable and traceable** is what matters. Daily testing usually gets stuck in a few places:

| The problem | What QA Toolkit does |
| --- | --- |
| **Constant context switching** — data, docs and logs each in a separate tab, formats tidied by hand | **One entry point** — 17 tools in one app, results exported uniformly as CSV / Excel / JSON / HTML |
| **AI is fast, review is slow** — checking generated content line by line by hand | **Verification has criteria** — 10 deterministic checks run first, then people sign off on semantic items |
| **Work leaves no trace** — how last week's data was made and who confirmed it cannot be reproduced | **Runs carry records** — every input, artifact fingerprint, verification report and signature stored in JSONL |
| **The tools are in English** — non-technical teammates cannot use them | **The UI follows the user** — Simplified Chinese / Traditional Chinese / English / Korean, auto-detected on first visit and switchable anytime |

### What people build with it

A few typical workflows — all supported out of the box, no code changes needed:

| Scenario | How | Tools used |
| --- | --- | --- |
| **Create messy data before API integration** | Turn on "unique + 20% empty + phone starts with 138" and generate a batch of edge-case accounts in one click | Data generator (modifiers + quality check) |
| **Regression triage after a requirement change** | Feed the requirement doc into the case generator, re-run Trace & Diff, review only affected cases | Test case generator |
| **Pre-release security baseline** | Import an OpenAPI doc, run the API health check, paste the report into the release checklist | API security testing |
| **Signed-off deliverables** | After a run, open Run History — machine checks first, then the owner signs, with an artifact fingerprint locking the version | Verification sign-off |
| **Offline test reports** | Package API execution results into a single HTML file; email it and the recipient just double-clicks | Offline report viewer |

See the [Interface and feature demos](docs/SCREENSHOTS.md) for animated walkthroughs of these flows.

## How it works

Pick a tool, produce a result, run verification and sign off — all in the same app:

```mermaid
flowchart LR
  A[Pick a tool] --> B[Fill in input<br/>docs · screenshots · params]
  B --> C[Run tool<br/>local compute · AI assist]
  C --> D[Produce result<br/>CSV · Excel · JSON · report]
  D --> E[Run history<br/>verification panel]
  E --> F[Machine checks each item]
  F --> G[Human sign-off]
  G --> H[Download delivery]
```

| Who | How they use it |
| --- | --- |
| **QA engineers** | Create data, write cases, diff docs and inspect logs by switching tools in one app |
| **API owners** | Standardize and diff specs, generate scripts for regression, export HTML reports |
| **Security engineers** | Run API baselines, static scans of mobile packages and web scans before release |
| **Project leads** | Review run history and verification reports, decide what is deliverable and who signed it |

Who ran it, with what input, whether verification passed and who signed — all kept in the record.

## 17 tools, by scenario

Switch tools from the sidebar. Every tool page has its own docs; four pages — API automation, API performance, API security and IP/domain lookup — also offer 📚 Run History with verification and sign-off.

| Scenario | Tools |
| --- | --- |
| Test design | Data generator · Test case generator · Defect performance analysis |
| API related | API dev tools · API automation · API performance · API security |
| Logs and data | Log analysis · JSON tools · BI data analysis |
| Text and content | Text compare · Word counter · Regex tester |
| Misc engineering | Time processor · Crypto tools · IP/domain lookup · Image processor |

<details>
<summary>Expand to see each tool's input and output</summary>

| Tool | When you need it | Output |
| --- | --- | --- |
| 🧬 Data generator | Integration data, form validation, boundary design; unique / empty-by-ratio / rule-filtered values, post-generation quality check, field templates and primary-key validation | Text, CSV, JSON, JSONL / Alpaca / ShareGPT |
| 📑 Test case generator | Turn requirement text or screenshots into a case draft, OCR + multiple models; requirement-case traceability matrix, coverage gaps, change diff, six test design methods; template parameters for extra constraints, post-generation quality check with failed-attempt trail | Excel, CSV, Markdown, JSON |
| 📊 Defect performance analysis | Defect turnaround and SLA stats, with ZenTao / JIRA / TAPD / Yunxiao | CSV |
| 🔧 API dev tools | Spec standardization, version diff, Mock and debug code (7 languages), assertion templates; API collaboration semantics (spec audit / example languages / mock scenarios / Karate skeleton) | JSON, Markdown, scripts |
| 🤖 API automation | Generate and run scripts from specs or pasted curl, three-scope variables + pre/post scripts for dependent requests, structured assertion/extraction selectors, reusable collections, JUnit XML export, failure categories + regression/flaky + history trends, JSON Schema contract assertions, jq-style queries, Git-friendly YAML collections, CSV data-driven runs, per-case controls, response snapshots, polling assertions + execution traces, tag filtering and environment matrix, HAR replay with noise fields, CLI/webhook notifications | Scripts + HTML / JUnit / CSV report |
| 🚀 API performance | Lightweight load testing, CSV params, transactions, P50/P90/P95/P99 percentiles; performance semantics (load plan, threshold gate, report checkup, config estimate) | HTML, JSON, CSV |
| 🛡️ API security | API baseline, APK/IPA/APPX static scan, web scan, Nuclei templates; security semantics (attack-surface discovery, risk grading, auth & evidence, CI gates, secret references) | Markdown, JSON, CSV, PDF |
| 📜 Log analysis | Format detection, gzip/zip import, level histogram, label facets, saved condition presets, alert thresholds, status code / IP / endpoint and anomaly insights | Stats tables, CSV |
| 🧩 JSON tools | Format, validate, diff, JSONPath extraction | JSON, text |
| 📊 BI data analysis | Data verification and visualization: dashboard-wide filters, calculated metrics, saved charts and multi-card dashboards, field X-Ray, metric alerts, quality checks and report export | Charts, Excel / CSV / HTML reports |
| 🆚 Text compare | Line/word diffs with change-group navigation and inline highlights, JSON structural diff, ZIP file comparison | Unified Diff, structural diff table, file manifest |
| 🔢 Word counter | Character / word / paragraph counts, word frequency, duplicate-line diagnosis, English readability scores, Japanese kana breakdown, three reading-speed tiers, social channel character checks | Multiple export formats |
| 🔣 Regex tester | Tune expressions, inspect groups, explain token-by-token, generate examples in several languages | Matches, token explanations, code snippets |
| 🕒 Time processor | Timestamp conversion, interval calculation, date arithmetic; semantic time (relative time, calendar periods, strict parsing, ISO weeks) | Time strings, semantic reports |
| 🔐 Crypto tools | Base64, MD5, SHA, RSA, URL, HTML, Unicode, Hex; automatic decode chains and recipe pipelines, Auto Bake, PIM/keyfile derivation | Result text, decode chain, recipe intermediates |
| 🌐 IP/domain lookup | IP ownership, domain info, URL parsing, bulk support; IP semantics (subnet math, log extraction, region comparison, WHOIS parsing) | Tables |
| 🖼️ Image processor | Format conversion, resize, crop, rotate, watermark; image inspection (attribute report, difference comparison, quality ladder, upscaling) | Image files, inspection reports |

</details>

> Curious what each tool actually looks like and where to click? See [Interface and feature demos](docs/SCREENSHOTS.md) — a per-tool "what it does / how to use it / what to look at" walkthrough, with animated flows for every tool and full-page screenshots. (Also available in [中文](docs/SCREENSHOTS.zh-CN.md).)
>
> Longer chains have their own deep-dive docs: [API automation](docs/tools/api-automation.md) ([中文](docs/tools/api-automation.zh-CN.md)) · [Single-file offline report viewer](docs/tools/report-viewer.md) ([中文](docs/tools/report-viewer.zh-CN.md)).

## Verification workflows and human sign-off

After a tool produces a result, you still need to decide whether it can be delivered. **📚 Run History** on four tool pages — **API automation, API performance, API security and IP/domain lookup** — has a verification panel: the machine checks what it can against the criteria, then a person signs off on the semantic items. Other tool pages focus on one-off output and don't offer run history or verification yet (the verification engine itself is tool-agnostic and can be called from code via a registered workflow).

| | One-off output | Run history | Verification workflow | Signed delivery |
| --- | :---: | :---: | :---: | :---: |
| **Keeps input and artifact fingerprint** | ✗ | ✓ | ✓ | ✓ |
| **Machine checks each item** | ✗ | ✗ | ✓ | ✓ |
| **Human confirmation of semantic items** | ✗ | ✗ | ◐ | ✓ |
| **Audit trail, revocable** | ✗ | ✗ | ✗ | ✓ |

<sub>✓ Supported　◐ Partial　✗ Not supported.</sub>

**How to use it**: run a tool → open Run History → select a workflow → click "Run verification" to see evidence → fill in signer and note → click "Sign off delivery". If you change your mind, click "Revoke signature"; the audit record stays.

<details>
<summary>Four built-in workflows</summary>

| Workflow | Applies to | Checks |
| --- | --- | --- |
| General delivery verification | Any tool | Non-empty, no placeholders, no plaintext credentials |
| Test-case delivery verification | Test case generator | Complete sections, content completeness, coverage for human confirmation |
| Structured data verification | JSON / structured results | Parseable JSON, no placeholders, no credentials |
| API case delivery verification | API automation | Contains request / assertion info, sensitive fields masked |

The machine side is backed by 10 deterministic checks: `non_empty`, `min_chars` / `max_chars`, `contains_all` / `contains_any` / `not_contains`, `no_placeholder`, `no_secret`, `json_parseable` and `manual`. Each report carries an artifact fingerprint (first 16 characters of the result text's SHA-256), so you are verifying exactly the artifact from that run.

</details>

<details>
<summary>Registering a custom workflow</summary>

No page changes needed — just register a workflow (overriding an existing name requires `replace=True`):

```python
from qa_toolkit.core.workflow_registry import WorkflowSpec, CriterionSpec, register_workflow

register_workflow(WorkflowSpec(
    key="my_team_delivery",
    name="My team delivery verification",
    tool="Data generator",          # leave blank for general use
    steps=("Generate result", "Independent check", "Owner sign-off"),
    criteria=(
        CriterionSpec("non_empty", "Result is non-empty", "non_empty"),
        CriterionSpec("must_include", "Has key fields", "contains_all", expected=["Name", "Phone"]),
        CriterionSpec("review", "Business rules confirmed", "manual"),
    ),
    source="my-team",
))
```

The `check` field must be one of the 10 checkers above; `manual` items are confirmed by the signer and do not count toward the machine gate. See [MANUAL.md](MANUAL.md) section 11 for all fields and more examples.

</details>

## How it compares

- **vs. online tool sites**: no copy-pasting between a dozen sites, data stays on your machine, output formats are consistent.
- **vs. writing your own scripts**: no rebuilding command lines each time; the tool page keeps params, docs and output together and can export reports.
- **vs. pure AI chat**: AI gives a draft; here you get deterministic verification, human sign-off and an audit trail, so results are traceable.
- **vs. commercial test platforms**: lightweight and local-first, with no account system to depend on; connect ZenTao / JIRA / TAPD / Yunxiao when you need team features.

<details>
<summary>Capability comparison</summary>

| Capability | Online tool sites | Own scripts | Pure AI chat | QA Toolkit |
| --- | :---: | :---: | :---: | :---: |
| Unified entry point and export for many tools | ◐ | — | — | ✓ |
| Runs locally, data stays on the machine | — | ✓ | — | ✓ |
| Built-in acceptance criteria and machine checks | — | ◐ | — | ✓ |
| Human sign-off and audit trail | — | — | — | ✓ |
| Screenshot-to-test-cases (OCR) | ◐ | — | ◐ | ✓ |
| Failure categories and regression/flaky marks | — | ◐ | — | ✓ |
| Cross-run pass-rate trends | — | ◐ | — | ✓ |
| JSON Schema contract assertions | — | ◐ | — | ✓ |
| Collections reviewable in Git (directory export) | — | ◐ | — | ✓ |
| jq-style unified queries (assert/extract) | — | ◐ | — | ✓ |
| Per-case toggle / continue-on-failure / skip_if | — | ◐ | — | ✓ |
| Response snapshot regression (example as baseline) | — | ◐ | — | ✓ |
| Random data / OTP and encrypted secret variables | — | ◐ | — | ✓ |
| Post-run webhook notifications (WeCom/DingTalk/Feishu) | — | ◐ | — | ✓ |
| Polling assertions and per-phase execution traces | — | ◐ | — | ✓ |
| Tag filtering / environment matrix / HAR replay | — | ◐ | — | ✓ |
| Self-contained report zip (HTML + attachments + JUnit) | — | ◐ | — | ✓ |
| Per-case state isolation (no implicit inheritance) | — | ◐ | — | ✓ |
| Assertion-level retry (idempotent reads only) | — | ◐ | — | ✓ |
| Request-level assertions / response fixture stubs | — | ◐ | — | ✓ |
| Failure fix-hint links and attachment retention policy | — | ◐ | — | ✓ |
| Interactive report viewer (single-file HTML, offline) | — | ◐ | — | ✓ |
| Layered dependencies / distributable wheel / CI test suite | — | ◐ | — | ✓ |
| Data constraints: unique / empty-by-ratio / values-match-rule | — | ◐ | — | ✓ |
| Built-in data quality check after generation (uniqueness / empties / distribution) | — | ◐ | — | ✓ |
| Encode load-test SLOs as thresholds with automatic Pass/Fail | — | ◐ | — | ✓ |
| Field templates first + primary-key constraint validation | — | ◐ | — | ✓ |
| LLM eval exports (JSONL / Alpaca / ShareGPT) | ◐ | ◐ | — | ✓ |
| Replay noise fields (dynamic values checked for presence only) | — | ◐ | — | ✓ |
| Template parameter injection (JSON constraints, no code edits) | — | ◐ | ◐ | ✓ |
| Generation quality check with failed-attempt audit trail | — | ◐ | — | ✓ |
| Log format auto-detection / gzip-zip import | ◐ | ◐ | — | ✓ |
| Log-level histograms / label facets / saved filters and alert thresholds | — | ◐ | — | ✓ |
| Dashboard-wide filters / semantic calculated metrics (AST allowlist) | — | ◐ | — | ✓ |
| Saved charts and multi-card dashboards / field X-Ray / metric alerts | ◐ | ◐ | — | ✓ |
| English readability scores / kana breakdown / social channel character checks | ◐ | ◐ | ✓ | ✓ |
| Regex token-by-token plain-English explanation / hover details / syntax cheat sheet | — | ◐ | — | ✓ |
| Bounded JSON repair with an itemized action trail | ◐ | ◐ | ✓ | ✓ |
| JSON structure stats / tree view / substring search | ◐ | ◐ | ✓ | ✓ |
| JSON compare ignoring whitespace / case / array order with diff filtering | ◐ | ◐ | — | ✓ |
| Live JSONPath queries (run as input changes) | ◐ | ◐ | ✓ | ✓ |
| Automatic decode chains / plaintext confidence / crib substring | ◐ | — | — | ✓ |
| Auto Bake / operation search / step-by-step recipes with intermediates | ◐ | ✓ | — | ✓ |
| Keyfile + PIM-to-iteration KDF drills | ◐ | ◐ | — | ✓ |
| Relative time / calendar period vs exact duration / strict parsing / ISO week calendar | ◐ | ◐ | ✓ | ✓ |
| Image attribute report / size-checked difference metrics (PSNR) / quality-size ladder | ◐ | ◐ | — | ✓ |
| IP subnet math / bounded log extraction / five-field region comparison / WHOIS text parsing | ◐ | ◐ | — | ✓ |
| Attack-surface list / CVSS-style risk grading / auth-flow coverage / evidence audit / CI gates / secret-reference audit | — | ◐ | — | ✓ |
| Spec dialect compatibility audit / multi-language example plan / mock scenario planning / Gherkin assertion skeleton | — | ◐ | — | ✓ |
| Chinese UI and multiple languages | ◐ | — | ✓ | ✓ |
| Ready to use, no setup | ✓ | — | ✓ | ✓ |

<sub>✓ Supported　◐ Partial or varies by product　— Not supported. Based on how each category typically works.</sub>

</details>

### Compared with well-known open-source projects

If you use or have heard of these projects, this table shows how QA Toolkit relates to them — different positioning, each with its own strengths.

The 5 most recently added comparison projects:

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Swagger UI](https://github.com/swagger-api/swagger-ui) | OpenAPI visualization and interactive "try it out" (2.0 / 3.0.x / 3.1.x / 3.2.0 compatibility matrix, plugin API, deep linking) | Low (static assets) | Reading docs and trying APIs in the browser | Spec dialect detection, the compatibility matrix and example-value audit informed the API collaboration semantics panel; no Swagger UI rendering, no $ref resolution, not an official schema validator |
| [Scalar](https://github.com/scalar/scalar) | Modern API reference and client (OpenAPI rendering, built-in API tester, multi-language code examples, themes and plugins) | Low (self-host or managed) | Good-looking, interactive API references | Multi-language example coverage planning and "audit first, then generate" informed the API collaboration semantics panel; no docs hosting, no runnable SDKs, no framework binding |
| [MSW](https://github.com/mswjs/msw) | Network-level API mocking (Service Worker interception, Express-like routing, one handler set across browser/Node/E2E) | Medium (npm integration) | Frontend integration and dependency decoupling | method + path + scenario handler planning plus path-parameter and duplicate-route checks informed the API collaboration semantics panel; no mock server, no request interception, no user-script execution |
| [Karate](https://github.com/karatelabs/karate) | Unified test framework (Gherkin DSL, match assertions, built-in mocks and performance; v2 rebuilt on Java 21) | Medium-high (JVM / Maven) | BDD-style API automation and data-driven tests | Gherkin skeletons and match assertion hints informed the API collaboration semantics panel; no DSL execution, no Java runtime, no real test runs |
| [Strix](https://github.com/usestrix/strix) | Open-source AI penetration testing (multi-agent recon/exploit/validate, real PoC verification, remediation reports) | High (LLM + sandbox) | Automated red teaming and vulnerability validation | Phased pentest planning and the "evidence before review" idea informed the security semantics panel; no AI agents or exploit actions, evidence audit only labels reviewable/needs-evidence |

<details>
<summary>Show the full comparison table (59 projects) and how to choose</summary>

**Full comparison table** (grouped by category, 59 projects)

> API debugging & traffic

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Hoppscotch](https://github.com/hoppscotch/hoppscotch) / Postman | API debugging client | Low | Everyday API calls and integration | Collection management, multi-language snippets and pre/post scripts inspired our API automation |
| [Bruno](https://github.com/usebruno/bruno) | Open-source API client (Postman alternative) | Low-Mid | Everyday API calls, Git-based collection collaboration | "Collections as plain-text folders", JSON Schema contract assertions, CSV data-driven runs and the CLI approach were adopted in API automation |
| [Keploy](https://github.com/keploy/keploy) | Real-traffic record/replay and dependency mocking platform | High (eBPF or host hooks) | Zero-instrumentation capture of real API traffic | Noise-field normalization and strict scoping informed HAR replay (no traffic capture, no hosted mocks) |

> Test platforms & defect management

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [MeterSphere](https://github.com/metersphere/metersphere) | Team-level continuous testing platform (case library / reviews / test plans / defects) | High (deploy + middleware) | Platform-based team management | Assertion selectors, pass-rate thresholds and the "re-verify after change" state design were adopted in sign-off |
| [Cometa](https://github.com/cometa-rocks/cometa) | Enterprise test platform (BDD + multi-engine + AI) | High (Docker/K8s) | Team-scale Web/API/mobile automation | jq-style unified queries, step-level controls, random data into variables, and response snapshot regression were adopted (platform shell excluded) |
| [MantisBT](https://github.com/mantisbt/mantisbt) | Classic bug tracker (PHP + DB) | High (deploy + database) | Team-wide defect lifecycle management | Defaults/user override split and upgrade-backup discipline informed layered settings (no bug tracker, no database) |

> Test design & case generation

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [ai_test_agent](https://github.com/ywq2019/ai_test_agent) | AI test case generation | Mid | Drafting test cases | Prompt configuration and the requirement-to-case traceability matrix were adopted in AI test design |
| [gotests](https://github.com/cweill/gotests) | Go table-driven test generator | Low (`go install`) | Generating Go test scaffolding in bulk | Template parameter injection, external templates and golden tests informed the case generator (no Go code emitted) |
| [qodo-cover](https://github.com/qodo-ai/qodo-cover) | Coverage-driven AI unit-test generation (unmaintained) | Mid (LLM + coverage tooling) | Closing unit-test coverage gaps | The generate → validate → log loop and failure feedback informed this project (no AGPL code, no live model calls in CI) |

> Reporting & engineering metrics

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Allure Report](https://github.com/allure-framework/allure2) | Multi-language test report engine | Mid (adapters required) | Test result insight and reporting | Failure categories, failed/broken attribution, history trends and regression/flaky marks, link templates were adopted in reports and sign-off |
| [DevPulse](https://github.com/scalefirstai/DevPulse) | Outcome-based engineering health metrics (KPIs + health score) | High (GitHub / Jira / PagerDuty hooks) | Continuous team delivery health monitoring | Outcome KPIs + 0–100 health score + four bands + cross-period shift guardrails informed defect performance (no DORA collectors, no always-on server) |
| [coverity_metrics](https://github.com/lejouni/coverity_metrics) | Coverity static-analysis metrics export (offline HTML / ZIP) | Mid (needs a Coverity DB) | Offline reports and trends for large static scans | Portable ZIP reverse-render, anonymized stable mapping and large-table cap informed the report chain (no Coverity integration, no Plotly) |

> E2E automation frameworks

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Playwright](https://github.com/microsoft/playwright) | Cross-browser E2E test framework | Mid (Node + browser binaries) | Web UI automation and E2E suites | Polling assertions, execution traces, tag filtering, environment matrix, HAR replay and self-contained reports were adopted (no browser engine) |
| [Cypress](https://github.com/cypress-io/cypress) | Browser E2E framework (command queue + time travel) | Mid (Node + browser) | Stable, diagnosable Web E2E | Per-case state isolation, declarative retryable assertions, request-level assertions, response fixtures/stubs, auth revalidation, fix-hint links and attachment retention were adopted (no browser driver, Time Travel UI, component testing or cloud service) |

> Data & synthetic data

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [SDV](https://github.com/sdv-dev/SDV) | Tabular synthetic data (statistical models) | High (ML deps + training) | Large high-fidelity tabular datasets | The "generate → evaluate" loop and field-metadata idea were adopted in the quality check and field templates; ML synthesis itself is out of scope |
| [Faker](https://github.com/fzaninotto/Faker) | Fake-data generation library | Low (pip) | Generating fake data inside code | `unique()` / `optional()` / `valid()` modifiers were adopted as the three data modifiers (declarative allowlist, regex length-capped against ReDoS) |
| [audiocraft](https://github.com/facebookresearch/audiocraft) | Audio generation models (MusicGen, etc.) | High (GPU + weights) | Audio / music generation | One-doc-per-model, install pitfalls up front, and split code/weight licensing informed our docs (audio generation is out of scope) |
| [distilabel](https://github.com/argilla-io/distilabel) | Synthetic data + AI feedback pipelines | Mid (LLM providers needed) | Preference datasets, LLM eval sets | LLM eval export formats (Alpaca / ShareGPT / JSONL) and the use-case wall were adopted; the LLM pipeline itself is out of scope |
| [easy-dataset](https://github.com/ConardLi/easy-dataset) | LLM dataset annotation tool | Low-Mid (desktop/NPM/Docker) | Dataset curation and labeling | Badge wall / News / demo video slots and scenario-grouped feature tables were adopted in the README (desktop packaging is out of scope) |

> Crypto and encoding

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [CyberChef](https://github.com/gchq/CyberChef) | Browser-based crypto/encoding workbench (recipes, Auto Bake, Magic detection) | Low (web / single file) | Peeling apart unknown encoding chains | Auto Bake, operation search, step-by-step recipes and intermediate results informed the crypto tools (no 2 GB files, breakpoints or URL sharing) |
| [Ciphey](https://github.com/Ciphey/Ciphey) | Automatic multi-layer decoder (decoder-chain search + plaintext checks) | Mid (CLI) | Finding plaintext when the cipher is unknown | Bounded-depth auto decode, heuristic plaintext scoring and a crib substring informed "Smart decode" (no Brainfuck execution, no hash cracking) |
| [VeraCrypt](https://github.com/veracrypt/VeraCrypt) | Open-source disk encryption (keyfiles + PIM iterations + hidden volumes) | Mid (installer) | Strong cross-platform encrypted volumes | Keyfile authentication factors and PIM-to-iteration conversion informed PBKDF2 (no container read/write, no hidden-volume claim) |

> Text comparison

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [delta](https://github.com/dandavison/delta) | Syntax-highlighting viewer for git diff (side-by-side, line numbers, word highlights, n/N navigation) | Low (apt / brew) | Reading code diffs in a terminal | Change-group navigation, side-by-side line numbers and inline word highlights informed text comparison (no TUI keys, no Git pager) |
| [difftastic](https://github.com/Wilfred/difftastic) | Structural diff based on syntax trees (30+ languages) | Mid (Rust binary) | Seeing real semantic changes after refactors | "Compare structure, fall back on parse failure" informed the JSON structural diff (no tree-sitter, no AST merge or patches) |
| [WinMerge](https://github.com/WinMerge/winmerge) | Windows file and folder comparison / merge tool | Low (installer) | Folder-level file-by-file review and merging | ZIP manifest comparison and bounded ignore options informed text comparison (no folder tree browsing or merge editing) |

> Log analysis

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [lnav](https://github.com/tstack/lnav) | Terminal log viewer (format detection + SQL queries + time histogram) | Low (brew / apt) | Browsing logs on one machine and locating spikes by time | Format auto-detection, transparent decompression and time histograms informed log analysis (no SQL console, no live tailing) |
| [Graylog](https://github.com/Graylog2/graylog2-server) | Centralized log management (Streams / search DSL / alerts) | High (server + storage) | Team-wide log collection and alerting | Saved queries and alert thresholds informed log analysis (no ingestion pipeline, no always-on service) |
| [Loki](https://github.com/grafana/loki) | Label-indexed log aggregation (LogQL + metric queries) | High (distributed deployment) | Cloud-native log aggregation and querying | Label facets informed log analysis — `key=value` / `[component]` extracts low-cardinality fields (no LogQL, no object storage) |

> BI and visualization

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Superset](https://github.com/apache/superset) | Enterprise BI platform (Explore / SQL Lab / semantic layer / dashboards) | High (Python + metadata DB) | Team self-service analytics and visualization | Dashboard-wide filters, calculated metrics, saved charts and multi-card dashboards informed the BI tool (no SQL Lab, no multi-tenancy) |
| [Metabase](https://github.com/metabase/metabase) | Self-service BI (X-Ray auto-exploration / questions / models) | Mid-High (JAR / Docker) | Business users exploring data themselves | Field X-Ray profiling and chart recommendations informed the BI tool (no question/model library, no subscriptions) |
| [Redash](https://github.com/getredash/redash) | Query-driven BI (parameterized queries / visualizations / alerts) | Mid (Docker + data sources) | SQL-centric reporting and alerting | Query alerting informed the BI tool — upper/lower metric thresholds, 0 disables them (no data-source management, no scheduled email) |

> Text statistics & readability

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Text-Statistics](https://github.com/DaveChild/Text-Statistics) | PHP text statistics and readability library (syllable counting plus grade formulas) | Low (Composer) | Checking readability of English content | Flesch / FK grade / Gunning Fog scores with rule-based syllable estimates informed the word counter (no Dale-Chall / Spache word lists, no pluralisation) |
| [text-count](https://github.com/sen-ltd/text-count) | Zero-dependency text statistics page (kana breakdown / word frequency / platform limits) | Low (static page) | Checking multilingual copy before publishing | Hiragana and katakana breakdown, three reading-speed tiers and six platform character limits informed the word counter (no theme switcher, no platform-specific weighting) |

> JSON processing

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [json_repair](https://github.com/mangiucugna/json_repair) | Python library that repairs broken JSON (strict fast path plus bounded heuristics) | Low (pip) | Fallback for model output and hand-pasted JSON | Strict-first parsing, an auditable repair trail and 200K-character / 12-step caps informed "Repair JSON" (no schema-guided repair, no semantic-equivalence promise) |
| [json-formatter](https://github.com/koniz-dev/json-formatter) | Browser JSON formatter (validation / tree view / search / statistics) | Low (static page) | Inspect structure and find fields quickly | Structure stats, tree view and substring search informed the parse result (no URL loading or keyboard shortcuts, keeping it local-first) |
| [JSONify](https://github.com/andy-zhangtao/JSONify) | Native macOS JSON tool (format / compare / JSONPath) | Low (dmg) | Three-in-one JSON work on a desktop | Ignore whitespace / case / array order, structure-only mode, diff filtering and live queries informed compare and query tabs (no native UI or session history) |

> Regex and text understanding

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [RegExr](https://github.com/gskinner/regexr) | Online regex learning / building / testing tool (live match + hover details + reference sheet) | Low (web) | Learn while writing, look up syntax | Hover-per-token details and the built-in syntax reference informed the regex tester's "Expression explained" tab (no community pattern library, no dual-engine switching) |
| [grex](https://github.com/pemistahl/grex) | Generate regexes from sample strings (DFA minimization + repetition quantification) | Low (CLI / Rust lib) | Derive a starting regex from samples | Repeated-substring quantification (`ababab` -> `(?:ab){3}`) informed example-based generation (no DFA state minimization, no full character-class conversion) |
| [regex-tester-with-explainer](https://github.com/0xelitesystem/regex-tester-with-explainer) | Regex tester + token-by-token plain-English explanation (single offline file) | Low (static page) | Understand someone else's regex | Plain-language per-token breakdown, color coding and engine-difference notes informed "Expression explained" (no browser themes, no regex generation) |

> Dates and time

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [dayjs](https://github.com/iamkun/dayjs) | 2kB lightweight date library (immutable, chainable, on-demand plugins/i18n) | Low (npm package) | Front-end date handling, relative time and formatting | relativeTime, customParseFormat strict parsing and advancedFormat Q/Do/X/x/WW tokens informed the time toolkit's semantic tab (no chainable API or browser bundle) |
| [Joda-Time](https://github.com/JodaOrg/joda-time) | Java date-time library (immutable domain model, multiple calendars, explicit time zones) | Low (Maven/Gradle) | Replacing legacy date APIs on the JVM | Separating Period from Duration and ISO8601 week-years informed period decomposition and ISO week info (no multiple calendar systems; project is maintained only for time-zone data) |
| [date-fns](https://github.com/date-fns/date-fns) | 200+ modular pure date functions with first-class time zones and i18n | Low (npm package) | Picking only the functions you need with tree-shaking | Left-closed/right-open isWithinInterval, bounded eachDayOfInterval and differenceInCalendar* informed interval analysis (no function-library distribution or browser engine) |

> Image processing

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Upscayl](https://github.com/upscayl/upscayl) | AI image upscaler (Real-ESRGAN + Vulkan, multiple models and before/after comparison) | Mid (Vulkan GPU required) | Enlarging low-resolution images | Before/after comparison and an honest "what it can/cannot do" boundary informed the image tool's upscaling tab; we only do interpolation + USM sharpening, with no GPU/models and no defocus repair |
| [ImageMagick](https://github.com/ImageMagick/ImageMagick) | Command-line image suite (identify / compare / transforms / compose + security policy) | Mid (C build) | Scripted batch work and image diagnostics | identify-style attribute reports and compare's PSNR/RMSE metrics informed "Image inspection"; we borrow the semantics and metrics, not external commands or the full format matrix |
| [Squoosh](https://github.com/GoogleChromeLabs/squoosh) | Browser-local compressor (multiple codecs + quality/size tradeoff + side-by-side comparison) | Low (web page) | Picking a small-enough compression level | The quality/size ladder and local-only processing design informed the "Quality ladder"; no browser/WASM codec bundle |

> Network diagnostics and IP semantics

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [k6](https://github.com/grafana/k6) | Modern load testing (tests as code / stages / thresholds) | Medium (Go + JS) | CI-native load tests | Staged load shapes and threshold gates inspired the performance semantics panel; no JS runtime or system metrics |
| [Locust](https://github.com/locustio/locust) | Plain-Python load testing (HttpUser / task weights / hatch rate / live UI) | Medium (pip + Python) | High-concurrency user simulation | wait_time / load-shape design inspired config estimates and curve comparison; no distributed workers |
| [Apache JMeter](https://github.com/apache/jmeter) | Load test platform (plan tree / thread groups / listeners / aggregate reports) | Medium (JDK + GUI) | Multi-protocol, recordable projects | Plan tree and listeners were the model; this pass adds a report checkup for long tails and error rates |
| [MyIP](https://github.com/jason5ng32/MyIP) | All-in-one IP toolbox (multi-source IP cards, WebRTC/DNS leaks, speed tests, WHOIS, subnet calculator) | Mid (self-hosted) | Full network troubleshooting and privacy diagnosis | Subnet math, bulk log extraction, side-by-side sources and snapshot diffs informed the IP semantic tab; no global probes, browser fingerprints, speed tests or PWA — all local |
| [ip2region](https://github.com/lionsoul2014/ip2region) | Offline IP localization library and xdb data framework (10-microsecond queries, unified IPv4/IPv6 API) | Low (library + data) | Offline, bulk geolocation | The country\|province\|city\|ISP\|ISO format informed region comparison; no bundled xdb and no accuracy promise, just normalization and side-by-side review |
| [weppos/whois](https://github.com/weppos/whois) | Pure Ruby WHOIS client and parser (auto server choice, 5-second timeout, structured fields) | Low (gem) | Domain/IP/ASN registration lookups | Object classification, server hints, timeout discipline and structured fields informed WHOIS parsing; pasted text only, no network calls and no claim of registry-equivalent verdicts |

> API docs & collaboration

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Swagger UI](https://github.com/swagger-api/swagger-ui) | OpenAPI visualization and interactive try-out; maintains a 2.0/3.0/3.1/3.2 compatibility matrix, plugins and deep linking | Low (static assets) | Sharing docs and trying APIs in the browser | Dialect/version detection, the compatibility matrix and example/schema audits informed the API collaboration semantics panel; no page rendering, no $ref resolution, not an official validator |
| [Scalar](https://github.com/scalar/scalar) | Modern API reference and client with OpenAPI rendering, try-it-out, multi-language code examples and theme plugins | Low (self-host or managed) | Polished, interactive API documentation | Multi-language example coverage planning informed the API collaboration semantics panel; no docs hosting, no SDK generation, no frontend-framework binding |
| [MSW](https://github.com/mswjs/msw) | Network-level API mocking with Service Worker interception, Express-like routing and one handler set reused across browser/Node/E2E | Medium (npm integration) | Frontend integration and dependency-decoupled tests | method + path + scenario handler planning with path-parameter and duplicate-route checks informed the API collaboration semantics panel; no server, no interception, no user-script execution |
| [Karate](https://github.com/karatelabs/karate) | Unified framework combining Gherkin DSL, match assertions, built-in mocks and performance testing (v2 on Java 21) | Medium-high (JVM/Maven) | BDD-style API automation and data-driven tests | Gherkin skeletons and match assertion hints informed the API collaboration semantics panel; no DSL execution, no JVM, no real test runs |

> API security testing

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| [Strix](https://github.com/usestrix/strix) | Open-source AI pentesting (recon/exploit/validate agents, findings confirmed by PoC) | High (LLM + sandbox) | Automated red teaming and real vulnerability validation | Phased pentest plans and evidence sufficiency checks (reviewable / needs-evidence) informed the security semantics panel; no agents, no exploit actions, no substitute for manual authz testing |
| [Astra](https://github.com/flipkart-incubator/Astra) | Automated REST API security testing (Postman/Swagger collections, auto login/logout detection, CI/CD) | High (Mongo + Celery + RabbitMQ) | API vulnerability scanning in the dev flow | Auth-flow coverage checks and severity CI gates informed the security semantics panel; no message queue, no active injection/brute force |
| [VulnAPI](https://github.com/cerberauth/vulnapi) | API DAST (discover, curl/OpenAPI scans, CVSS/OWASP reports, config-based secret references) | Medium (Go binary) | Authorized API discovery and reporting | Discover surface list, CVSS-style risk grading and env/file/command/oauth2 secret-reference discipline informed the security semantics panel; no requests, not official CVSS, no real scanning |

> This tool

| Project | What it is | Setup cost | Best for | How it relates to QA Toolkit |
| --- | --- | --- | --- | --- |
| **QA Toolkit** | Local toolbox for test engineers | Low (pip / Docker) | Producing complete deliverables for individuals or small teams | — |

**How to choose:**

- Everyday API debugging → Hoppscotch / Postman-style clients are more ergonomic
- Already have a test framework and just want a polished shareable report → Allure Report with its adapters
- Team collaboration with platform-grade case libraries / reviews / defect flows → MeterSphere is a mature choice
- Only need AI-drafted test cases → ai_test_agent works directly
- Want a local open-source alternative to Postman (mostly API calls) → Bruno is the better fit
- Just want to turn timestamps into plain language, tell "1 month" from 30 days, or check cross-year week ownership → the time toolkit's semantic tab answers directly; pick dayjs / date-fns as a library inside your project, or Joda-Time on the JVM (prefer java.time for new code)
- Need to inspect image attributes, quantify how much two screenshots differ, or pick a small-enough compression level → the image toolkit's inspection tab gives you a report; for AI upscaling use Upscayl (needs a GPU), for scripted batch work use ImageMagick, for browser-local compression use Squoosh
- To decide whether a load test meets its SLO or plan a staged ramp first, use the API performance tool's "Performance semantics" panel for Pass/Fail verdicts and capacity estimates; choose k6 for CI-ready scripted tests, Locust for high-concurrency user simulation, or Apache JMeter for multi-protocol, recordable projects
- To check whether an OpenAPI document can be rendered, line up multi-language examples, plan mock scenarios, or start a BDD skeleton before filling in assertions, use API dev tools' "API collaboration semantics" panel; pick Swagger UI for docs and try-it-out, Scalar for modern docs with code examples, MSW for reusable network-level mock handlers, or Karate for real BDD + performance runs
- To self-check an authorized API before release, list its attack surface, set severity CI gates, or verify secrets aren't committed in plain text, use the API security tool's "Security semantics" panel; choose Strix for AI-driven pentest validation, Astra for collection-driven full API scanning, or VulnAPI for CVSS/OWASP DAST reports
- To calculate subnets, pull every IP out of a long log, or line up two geolocation sources field by field, use the IP tool's "IP semantics" tab; choose MyIP for full IP cards, leak checks and global probes (self-hosted), ip2region for an offline bulk localization library, or weppos/whois for real WHOIS network lookups
- Need a team-level Web/mobile BDD platform with visual AI steps → Cometa is the better fit (if you can handle Docker/K8s)
- Writing Web UI end-to-end tests → Playwright / Cypress is the right tool (we don't ship a browser engine; we only borrow their determinism mechanisms)
- Generating fake data inside code → Faker as a library is the most direct; come back to the data generator when you need "unique / empty-by-ratio / rule-filtered" values
- Want to know whether a generated batch is any good → SDV scores it 0–100 but needs ML training; here you get a lightweight, zero-dependency check
- Building LLM preference or eval datasets → distilabel / easy-dataset go further; this project only covers the export-format part
- Recording real traffic and auto-mocking dependencies → Keploy is the better fit; here you import HAR and declare noise fields for stable replay
- Generating table-driven test scaffolding for Go functions → gotests is purpose-built; this project only borrows its template-parameter mechanism
- Want coverage-driven unit-test generation → qodo-cover is a reference design (unmaintained, AGPL); here you get a static quality check and audit trail instead
- Need continuous team delivery health monitoring (Cycle Time / MTTR) → DevPulse is the better fit; this project borrows only the outcome health score and four bands, not the data collectors
- Need offline reports and quarter-over-quarter trends for Coverity static scans → coverity_metrics is purpose-built; here you get ZIP reverse-render and anonymized delivery
- Need team-wide defect lifecycle management (workflows / permissions / custom fields) → MantisBT is mature; this project borrows only config layering and upgrade-backup discipline
- Browsing logs on one machine and locating spikes by time or level → lnav is handier; here the same ideas feed statistics tables inside the test workflow
- Need team-wide collection, streaming queries and centralized alerting → Graylog / Loki are the complete answer; here you get local-file filters, label facets and threshold hints
- Need team self-service BI with SQL Lab and models → Superset / Metabase are the better fit; here it is one dataset with linked filters, calculated metrics and field profiling
- Need SQL-centric parameterized reports with scheduled delivery → Redash is purpose-built; here alerts only annotate metrics on already-imported data
- Reading git diffs in a terminal with themes and n/N jumps → delta is handier; here the ideas become change-group navigation, side-by-side line numbers and inline word highlights
- Need to see semantic changes after a refactor → difftastic covers 30+ languages; here only JSON gets a lightweight structural diff, with fallback to line diff on parse failure
- Need to compare a whole folder and merge files → WinMerge is the complete tool; here you get a ZIP text-file manifest with strict size and path limits
- Need readability grade formulas for English content → Text-Statistics covers more formulas; here you get Flesch / FK / Gunning Fog with rule-based syllable estimates, with explicit fallback for Chinese/Japanese
- Need per-platform exact character counting or a theme switcher → text-count style pages fit better; here you get kana breakdown, three reading-speed tiers and six local estimates, never a platform guarantee
- A model returned JSON with comments, single quotes or a truncated tail, and you need to see exactly what was changed → json_repair is more specialized; here you get bounded heuristics with an itemized repair trail, and human review stays mandatory
- Just want to inspect structure, search fields and see stats → json-formatter is lighter; here the same ideas live inside the parse result, with data staying local
- Want format, compare and JSONPath in one desktop app → JSONify is more complete; here you get its comparison options, diff filtering and live queries, without a native shell or session history
- Want to drag operations, set breakpoints and share recipe URLs in a browser → CyberChef is more complete; here you get Auto Bake, operation search and step intermediates with input kept locally
- Want to crack hashes or run Brainfuck from the command line → Ciphey is the right tool; here you get bounded encoding-chain detection that always asks for human review
- Need to create or mount real encrypted or hidden volumes → use VeraCrypt; here the keyfile and PIM ideas only drive local KDF parameter drills
- Need the full "requirements → cases → execution → report → sign-off" chain with data staying on your machine → that's where QA Toolkit fits

We adopt good designs from these projects where they fit (trade-offs recorded in `DESIGN.md`), but the boundary is clear: no multi-tenancy, no hosted mocks, no heavyweight script engine — determinism and low friction of a single-machine tool come first.

</details>

## Architecture overview

**These hard parts are already handled:**

| Hard part | How QA Toolkit handles it |
| --- | --- |
| Many tools, scattered entry points | One page router and config center, one sidebar switcher, docs on every tool page |
| Cannot judge whether a result is trustworthy | Run history carries an artifact fingerprint; verification checks by machine, then signs off by a person |
| High cost of maintaining many languages | Dictionaries stored as "Chinese source text → translation"; uncovered text falls back to the original |
| Slow first paint | Images resized to display size and cached, CSS compacted, always-on scripts merged into one component |
| Cloud app goes to sleep | A scheduled task wakes it with a real browser every 6 hours, handling the sleep confirmation button |
| Keys scattered in code | Secrets go through Streamlit Secrets; template in repo, real values out of repo |
| Prompts need frequent tuning | Prompts live in YAML — edit and it takes effect without a rebuild; key design trade-offs in [DESIGN.md](DESIGN.md) |
| Wondering if defect performance improved | Outcome-based health score (0–100 + four bands) plus baseline snapshot comparison; no trend guesswork from a single run |
| Sharing reports externally without leaking names or needing the original folder | `--anonymize` swaps case names/IDs for stable aliases (mapping kept separate); `report-from-zip` reverse-renders the archive into offline HTML |
| Running in CI without launching the whole UI | A standalone `cli.py` reuses the same execution core to run a collection and emit JUnit / reports in one command — no second engine |
| Sharing a report with someone who has nothing installed | The viewer builds into a single dependency-free HTML file shipped with the package; it opens in a browser with no Node or Python needed |
| Config edits surviving upgrades | Layered settings (built-in defaults + user override), backed up before write with tightened permissions |
| Benchmark features piling up inside pages | Semantics live in `utils/*_parity.py` pure functions; pages keep only thin tabs and buttons, with explicit caps on log scanning and WHOIS parsing |

```mermaid
flowchart TB
  subgraph Entry[Entry]
    A[streamlit_app.py UI entry]
    A2[cli.py command-line entry]
  end
  subgraph UI[UI layer]
    B[Tool pages ui/pages]
    C[Shared components ui/components]
    D[i18n four-language dictionaries]
  end
  subgraph Core[Capability layer]
    E[Tool cores tools]
    F[API automation/performance/security]
    G[Verification and audit core]
    R[Report rendering reporting]
    S[Local semantics utils/*_parity.py]
  end
  subgraph Viewer[Offline report viewer]
    V1[web/report-viewer TypeScript source]
    V2[report_viewer.html shipped with the package]
  end
  subgraph Out[Output layer]
    H[CSV/Excel/JSON/reports]
    I[workspace run history]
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

> The report viewer is a dependency-free TypeScript rendering layer (`web/report-viewer/`) built with Node's built-in TypeScript stripping. Its `report_viewer.html` artifact ships inside the Python package, and the Python side only inlines data — end users never install Node. See the [architecture review](docs/architecture-review.zh-CN.md).

<details>
<summary>Usage boundaries</summary>

- **Security testing is a baseline self-check tool, not an attack platform**: use it only on authorized targets, don't point it at production, and automated scanning is no substitute for manual security testing.
- **AI-generated cases are a draft**: business rules and boundary conditions still need your review.
- **Don't start load testing with high concurrency in Streamlit**: verify the script and assertions at small scale first, then raise the thread count.
- **Cloud artifacts are temporary**: `workspace/` is not kept long term, so download results when done.

</details>

## Where does my data go?

Short version: **by default it all stays on your machine. This app has no backend server and doesn't ship your files anywhere.**

- **Local runs**: all tools execute on your own machine; `workspace/` holds uploads, reports and task-run records. Most tools work without signing in or going online.
- **AI models**: prompts are sent to the model provider you choose (Qwen / ERNIE / Spark / ChatGLM) only when a key is configured; without a key, nothing is sent. What you send is visible to that provider — don't put sensitive data into test-case text if that matters to you.
- **Cloud demo**: deployed on Streamlit Community Cloud with ephemeral instances; `workspace/` is not persisted — don't upload sensitive data, and download your outputs when you're done.
- **Secrets**: `.streamlit/secrets.toml` lives only on your machine or in the Cloud backend, and is in `.gitignore` so it won't be committed. The repo only ships the `.streamlit/secrets.toml.example` template.
- **Keep-awake job**: the scheduled task only visits the app's own URL and waits for rendering; it uploads no data.

**Telemetry and updates**: this open-source build has **no analytics, no crash reporting and no data collection**. When running locally, apart from the AI model calls you trigger yourself, the app makes no outbound data flow. The Cloud demo is hosted by Streamlit Cloud, whose platform-level records follow Streamlit's own data policy; updates are picked up manually from [Releases](https://github.com/LUCAS-LYX025/qa-toolkit/releases) — there is no background auto-update channel.

| What you do | Where the data goes |
| --- | --- |
| Use local tools (data generation / regex / JSON / logs) | Only in local memory and `workspace/` — never leaves the machine |
| Generate cases with AI (key configured) | Prompts go to the model provider you chose |
| Run API automation / performance / security tests | Requests go to the target address you entered |
| Upload a file on the Cloud demo | Streamlit Cloud's ephemeral instance, not retained long-term |
| Download a report / output | Straight to your own browser |

## FAQ

<details>
<summary><b>I work alone. Is this overkill?</b></summary>

No. One command runs it locally, with no account system or team setup. Use Run History only when you need verification and sign-off; results come out fine without it.

</details>

<details>
<summary><b>How do I switch the UI language? Does it reset?</b></summary>

Use the "UI language" dropdown at the top of the sidebar (the sidebar starts collapsed — click `»` in the top-left to open it) — switching is instant, no restart. The URL gains a parameter like `?lang=en-US` and the choice is stored in the browser, so you can also share a link with the parameter. Without a parameter, the browser language is detected automatically (including `Accept-Language` weights); if that fails, Simplified Chinese is used. Priority: manual choice > saved browser preference > auto-detection > default Simplified Chinese.

</details>

<details>
<summary><b>Can I use it without an API key?</b></summary>

Yes. Apart from AI features such as the test case generator, no tool needs a key. To try the AI features, set a demo key in Secrets and the "Free demo" entry in the UI becomes usable.

</details>

<details>
<summary><b>Does it work on mobile?</b></summary>

The UI adapts to mobile screens for viewing results and downloading files. For large uploads or load testing, a desktop browser is recommended.

</details>

<details>
<summary><b>Is the project actively maintained?</b></summary>

Yes. Recent work includes a fix for first-visit language detection, a slimmer first-paint component tree, cloud keep-awake scheduling and a fix for switching tool cards repeatedly. To add a tool or language, open a PR or Issue as described below.

</details>

## Roadmap

Listed newest version first; only the current latest version is expanded by default, while older versions and the roadmap ahead are collapsed below. Each version shows its release date.

### v1.7.9 · 2026-12-28

| Status | Item |
| --- | --- |
| ✅ Shipped | Dependency upkeep: plotly 7.3.0 and openai 3.76.1 bumped; python-dateutil and reportlab stay pinned due to conflicts with the holidays / streamlit locks (#646) |
| ✅ Shipped | All 1417 tests pass; CI 5/5 green |

<details>
<summary>Show earlier versions and the roadmap ahead (v1.7.8 → v1.0.0, 19 versions)</summary>

### v1.7.8 · 2026-12-23

| Status | Item |
| --- | --- |
| ✅ Shipped | Dependency upkeep: PyYAML 6.0.5 (including the CVE-2026-142207 fix), faker 40.83.0, pycryptodome 4.8.0, urllib3 2.8.1 and openai 3.72.0; reportlab and python-dateutil stay pinned due to conflicts with streamlit / holidays locks (#644) |
| ✅ Shipped | All 1417 tests pass; CI 5/5 green |

### v1.7.7 · 2026-12-17

| Status | Item |
| --- | --- |
| ✅ Shipped | Inspired by performance-engineering practice: token-level text diff gains a large-text sampling guard, about 10x faster on long inputs, with new unit tests (#641) |
| ✅ Shipped | Recaptured all 19 static screenshots and 20 demo animations to match the current UI (#640) |
| ✅ Shipped | Dependency upkeep: cryptography bumped to the 51.0.1 security patch; reportlab / python-dateutil / openai stay pinned due to conflicts with existing locks (#642) |
| ✅ Shipped | All 1417 tests pass; test-count wording synced across News, roadmap, security and contributing docs |

### v1.7.6 · 2026-12-13

| Status | Item |
| --- | --- |
| ✅ Shipped | Strix / Astra / VulnAPI parity: a "Security semantics" panel in API security (attack-surface discovery / CVSS-style risk grading / auth-flow coverage / evidence audit / CI gates / secret-reference audit), 31 unit tests + 6 AppTest page tests + 1 E2E file (#637) |
| ✅ Shipped | Swagger UI / Scalar / MSW / Karate parity: an "API collaboration semantics" panel in API dev tools (spec audit / example languages / mock scenarios / Karate skeleton), 32 unit tests + 7 AppTest page tests + 1 E2E file (#638) |
| ✅ Shipped | Both demo docs gain three panel screenshots, plus new regression locks for section order and cross-chapter sync; all 1415 tests pass and test-count wording is synced across News, roadmap, security and contributing docs |

### v1.7.5 · 2026-12-08

| Status | Item |
| --- | --- |
| ✅ Shipped | MyIP / ip2region / weppos/whois parity: a new "IP semantics" tab in the IP toolkit (subnet math + EUI-64, bounded log extraction, five-field region comparison, WHOIS object classification and text parsing), 17 new unit tests plus one E2E file (#632) |
| ✅ Shipped | k6 / Locust / Apache JMeter parity: a "Performance semantics" panel in the API performance page (load plan, threshold gate, report checkup, config estimate), 21 new unit tests plus one E2E file (#634) |
| ✅ Shipped | User-input regexes replaced with a hand-written scanner before merge, clearing two CodeQL polynomial-backtracking alerts; all 1329 tests pass and test-count wording is synced across News, roadmap, security and contributing docs |

### v1.7.4 · 2026-12-08

| Status | Item |
| --- | --- |
| ✅ Shipped | dayjs / Joda-Time / date-fns parity: a "Semantic time" tab in the time toolkit (relative time, calendar periods vs exact durations, strict parsing, interval semantics, ISO week calendar, advanced format tokens), 32 new unit tests plus one E2E file (#627, landed with #628) |
| ✅ Shipped | Upscayl / ImageMagick / Squoosh parity: an "Image inspection" tab in the image toolkit (attribute report, difference comparison, quality ladder, upscaling), 16 new unit tests plus one E2E file (#628) |
| ✅ Shipped | Post-merge global docs pass: closed registration gaps in the capability table, tool table and both demo docs, added six regression locks with negative verification, aligned roadmap status (#629 / #630) |
| ✅ Shipped | All 1280 tests pass; test-count wording synced across News, roadmap, security and contributing docs |

### v1.7.3 · 2026-12-07

| Status | Item |
| --- | --- |
| ✅ Shipped | Completion release: the v1.7.2 tag predates #620 / #621, so this version formally ships the crypto tools (CyberChef / Ciphey / VeraCrypt) and JSON tools (json_repair / json-formatter / JSONify) |
| ✅ Shipped | Dependency bumps (#623), CI action bump (#622), global README consistency pass (#625): fixed comparison-table collapse tags, synced counts and four-language docs |
| ✅ Shipped | Homepage display polish: only the 5 newest comparison projects stay visible, the full table and "how to choose" are collapsed; the roadmap expands only the latest version; the architecture overview now shows the standalone CLI and TypeScript report viewer |
| ✅ Shipped | Release messaging fix: News and roadmap now point to v1.7.3, with an honest note about what v1.7.2 actually shipped |

### v1.7.2 · 2026-12-06

| Status | Item |
| --- | --- |
| ✅ Shipped | delta inspired: previous/next change-group navigation, side-by-side line numbers and context, inline word highlights, syntax-highlight choice |
| ✅ Shipped | difftastic inspired: JSON path-based structural diff, object key order ignored, fallback to line diff on parse failure or budget overrun |
| ✅ Shipped | WinMerge inspired: ZIP file comparison and manifest, glob filter, path and decompression safety limits |
| ✅ Shipped | Global docs sync: Chinese/English benchmark table, how-to-choose, capability table and roadmap, DESIGN, MANUAL, demos plus contributing/security docs |
| ✅ Shipped | Text-Statistics inspired: Flesch / FK grade / Gunning Fog English readability scores with rule-based syllable estimates |
| ✅ Shipped | text-count inspired: hiragana/katakana breakdown, three reading-speed tiers, six social platform character checks |
| ✅ Shipped | RegExr inspired: hover details and syntax cheat sheet · grex inspired: Repeated-substring quantification · regex-tester-with-explainer inspired: token-by-token plain-English explanation |
| ✅ Shipped | json_repair inspired: strict fast path plus bounded repair (comments / single quotes / trailing commas / truncated brackets) with an itemized action trail |
| ✅ Shipped | json-formatter inspired: structure stats, tree view, substring search, local UTF-8 file upload and indent options |
| ✅ Shipped | JSONify inspired: ignore whitespace / case / array order, structure-only mode, diff buckets and live JSONPath queries |
| ✅ Shipped | JSON tool regression: 10 new unit tests plus one E2E file, full pytest suite 1220 passing |
| ✅ Shipped | Word counter regression: 14 new unit tests plus one E2E file, full pytest suite 1184 passing |
| ✅ Shipped | CyberChef inspired: Auto Bake, operation search, recipe pipelines with step intermediates, input kept locally |
| ✅ Shipped | Ciphey inspired: bounded-depth auto decode, plaintext confidence scoring and a crib substring, with mandatory human review |
| ✅ Shipped | VeraCrypt inspired: keyfile authentication factors and PIM-to-iteration conversion for PBKDF2 (no container compatibility) |
| ✅ Shipped | Crypto regression: new unit tests and E2E for auto decode, recipes, Auto Bake and PIM switching, plus four-locale docs sync |
| ✅ Shipped | Dependency updates (#623): cryptography 51 / Faker 40.69 / pycryptodome 4.7 / OpenAI 3.63; reportlab pinned to 4.5.1 (5.x needs pillow>=13, conflicting with Streamlit's pillow<13) and python-dateutil pinned to 2.9 (3.x has no compatible holidays release), pip resolution and full suite verified |

### v1.7.1 · 2026-12-05

| Status | Item |
| --- | --- |
| ✅ Shipped | lnav / Graylog / Loki inspired: log format detection, gzip/zip import, level histograms, label facets, saved filters and alert thresholds (#613) |
| ✅ Shipped | Superset / Metabase / Redash inspired: dashboard-wide filters, AST-allowlisted calculated metrics, saved charts and multi-card dashboards, field X-Ray, metric alerts |
| ✅ Shipped | Global docs sync: Chinese/English benchmark table, how-to-choose, capability table and roadmap, DESIGN, MANUAL, demos plus contributing/security docs |

### v1.7.0 · 2026-12-04

| Status | Item |
| --- | --- |
| ✅ Shipped | Six UI engineering fixes: three-tier responsive breakpoints, focus ring and skip link, `html lang` synced to UI language, core-only decoupled Zentao adapters, honest feedback copy, version panel with single source of truth |
| ✅ Shipped | Three core refactors: generated-script runtime extracted to a real module, typed store facade for cross-page `session_state`, cancellable/streaming subprocess handle |
| ✅ Shipped | Dependencies: Streamlit 1.65 / pandas 2.3 / NumPy 2.2 / Plotly 7 (#603) |

### v1.6.0 · 2026-12-04

| Status | Item |
| --- | --- |
| ✅ Shipped | DevPulse inspired: outcome-based health score for defect performance (0–100 + four bands + baseline shift guardrail) |
| ✅ Shipped | coverity_metrics inspired: report ZIP reverse-render, anonymized stable mapping, large-table cap |
| ✅ Shipped | MantisBT inspired: layered settings (built-in defaults + user override) with upgrade backup |

### v1.5.3 · 2026-12-03

| Status | Item |
| --- | --- |
| ✅ Shipped | Keploy inspired: HAR/API replay noise fields (dynamic values checked for presence only; wired through CLI, UI and artifacts) |
| ✅ Shipped | gotests inspired: case-generation template parameters (JSON constraints) with prompt placeholders and regression locks |
| ✅ Shipped | qodo-cover inspired: generation quality check (duplicates / missing fields / distribution / score) plus failed-attempt JSON trail |

### v1.5.2 · 2026-12-03

| Status | Item |
| --- | --- |
| ✅ Shipped | Faker inspired: data modifiers unique / optional / valid (all 8 rules exposed in the UI) |
| ✅ Shipped | SDV inspired: post-generation quality check (uniqueness / empty ratio / distribution) plus field templates and primary-key validation |
| ✅ Shipped | distilabel inspired: LLM eval exports JSONL / Alpaca / ShareGPT |
| ✅ Shipped | audiocraft / easy-dataset inspired: per-tool deep docs plus README badge wall, News and use-case wall |

### v1.5.1 · 2026-12-03

| Status | Item |
| --- | --- |
| ✅ Shipped | Demo animations for every tool (20) + bilingual demo docs + sidebar collapsed by default |

### v1.5.0 · 2026-12-02

| Status | Item |
| --- | --- |
| ✅ Shipped | Repository SEO: Description and Topics tuned to real search intent |
| ✅ Shipped | Security baseline and multi-stage containers (CLI / UI images), CodeQL triage |
| ✅ Shipped | Dependency floor lock semantics fixed: safety floor separated from selected version |
| ✅ Shipped | Layered dependencies (13 unused packages removed), `pyproject.toml` + `qa-toolkit` command, CI pytest suite, CodeQL dual-language matrix |

### v1.4.0 · 2026-12-02

| Status | Item |
| --- | --- |
| ✅ Shipped | TypeScript interactive report viewer (offline single file), `report-viewer` command, architecture review and language trade-offs |

### v1.3.0 · 2026-12-02

| Status | Item |
| --- | --- |
| ✅ Shipped | Allure inspired: failure categories, history trends, regression/flaky marks, link templates |
| ✅ Shipped | Bruno inspired: JSON Schema contract assertions, YAML collection export, CSV data-driven runs, CLI |
| ✅ Shipped | Cometa inspired: jq-style queries, per-case controls, random data into variables, response snapshots, webhook notifications, encrypted variables |
| ✅ Shipped | Playwright inspired: polling assertions, execution traces, tag filtering, environment matrix, HAR replay, report zip, xfail |
| ✅ Shipped | Cypress inspired: per-case state isolation, assertion-level retry, request-level assertions, response fixtures/stubs, auth revalidation, fix-hint links, attachment retention policy |

### v1.2.0 · 2026-12-02

| Status | Item |
| --- | --- |
| ✅ Shipped | hoppscotch inspired: sandboxed DSL variables, collections, JUnit XML, multi-language snippets |
| ✅ Shipped | MeterSphere inspired: structured assertions, three-scope variables, sign-off re-verification |

### v1.1.0 · 2026-12-02

| Status | Item |
| --- | --- |
| ✅ Shipped | ai_test_agent inspired: prompt config, traceability matrix, AI diff, 6 test methods |

### v1.0.0 · 2026-12-02

| Status | Item |
| --- | --- |
| ✅ Shipped | 17 tools with a four-language UI |
| ✅ Shipped | Verification workflows, human sign-off and audit trail |
| ✅ Shipped | First-paint performance work and cloud keep-awake |
| ✅ Shipped | Browser-based end-to-end regression framework |

### In progress / Planned

| Status | Item |
| --- | --- |
| 🔄 In progress | Browser regression coverage for more tool pages |
| 📋 Planned | More languages and tools (requests welcome in Issues) |

</details>

## Community

- **Bugs and feature requests**: [GitHub Issues](https://github.com/LUCAS-LYX025/qa-toolkit/issues)
- **Code and docs**: [Pull Requests](https://github.com/LUCAS-LYX025/qa-toolkit/pulls)
- **Live demo**: [Streamlit Cloud](https://lucas-testtool-online.streamlit.app/)

## Contributing

Issues, docs and code are all welcome. Before you start, please read the [Code of Conduct](CODE_OF_CONDUCT.md) and the [Contributing guide](CONTRIBUTING.md) ([简体中文](docs/contributing.zh-CN.md)).

1. Fork the repo, create a branch and commit your changes following project conventions.
2. Run `pytest` to confirm there are no regressions.
3. Open a Pull Request describing what changed and how you verified it.

<details>
<summary>Developer guides</summary>

| Goal | Read |
| --- | --- |
| Run tests | `pytest` (1417 cases) or `pytest tests/test_data_generator.py -v` |
| Add a tool | See page modules under `src/qa_toolkit/ui/pages/` and `config/tool_routes.py` |
| Add a language | `src/qa_toolkit/config/locales/*.json`, add entries as "Chinese source text → translation" |
| Add a verification workflow | `src/qa_toolkit/core/workflow_registry.py` |
| Browser E2E regression | Maintained in a separate local E2E project (35 test files), not shipped with this repository; public contributors use the full `pytest` suite as the acceptance gate, and can request an E2E run by describing the scenario in an Issue |
| Full manual | [MANUAL.md](MANUAL.md) |

</details>

### Contributors

<a href="https://github.com/LUCAS-LYX025/qa-toolkit/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=LUCAS-LYX025/qa-toolkit" alt="Contributors" />
</a>

## Security

Found a security problem? Please don't disclose it in a public issue. Follow [SECURITY.md](SECURITY.md) to report it privately through GitHub ([简体中文](docs/security.zh-CN.md)). See "Usage boundaries" above for the limits of the security testing module. Every tool went through an independent audit; fixes are recorded in [QA_AUDIT_REPORT.md](QA_AUDIT_REPORT.md).

## License and acknowledgements

This project is released under the [MIT License](LICENSE) — free to use, modify and commercialize, provided the copyright notice is retained. See the [Code of Conduct](CODE_OF_CONDUCT.md), the [Contributing guide](CONTRIBUTING.md) and the [Security policy](SECURITY.md).

Thanks to Streamlit, pandas, Faker, pytest, Pillow and other open-source projects, and to Qwen, Ernie Bot, Spark and ChatGLM for their model capabilities. Being listed here does not mean these projects endorse QA Toolkit.
