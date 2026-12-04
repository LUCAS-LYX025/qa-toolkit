# API automation: from spec to archive

This is the longest chain in the toolbox. This page covers the chain itself; for what each step looks like on screen, see [Interface and feature demos](../SCREENSHOTS.md#31-api-automation-testing).

## The whole chain

```
Import spec → Preview endpoints → Generate cases → Run → Read report → Archive
```

The easiest step to get wrong is **step 2** — whether the generated cases are correct depends entirely on how carefully you check things there.

## 1. Import

Drag-and-drop upload, 50 MB per file. Formats: `XLSX / XLS / JSON / HAR / BRU / TXT / MD / YAML / YML`. You can also paste a Curl command.

No spec at hand? Click **🧬 JSONPlaceholder** or **👥 ReqRes** for built-in samples. Three numbers appear immediately: **current endpoint count / source / execution mode**. Get those right before moving on.

## 2. Preview endpoints (critical)

In **Step 2 Preview endpoints**, expand each endpoint and check:

| Check | Common mistake |
| --- | --- |
| HTTP method | GET/POST swapped, so parameters land in the wrong place |
| Path | Missing version prefix (`/v1/...`) |
| Request body | Nested structure flattened, or an array reduced to its first element |
| Expected status | Treating business error code `200` as success |

Skip this step and the generated cases are wrong no matter how polished they look.

## 3. Generate and run

Once the list checks out, generate and run. Worth enabling:

- **Auth self-healing**: configure `auth_validate` (a restricted-DSL expression that can read the variable pool) with `auth_retry: 1`. The pre-script checks the session before each request and retries once if the token expired, instead of failing the whole batch.
- **Failure attachments**: failed cases write the full request headers, parameters and response headers/body to `workspace/api_cases/attachments/<case>_attachment.json`. The report shows a truncated body; the attachment has the full one.
- **Replay noise fields**: HAR replay often fails on timestamps, random IDs and trace IDs. In Step 3, open "Replay noise fields" and write dotted paths (`*` supported). Matching values are replaced by a sentinel during generation: the field must still exist, but its value is not compared. CLI equivalent: `--noise-field data.createdAt` (repeatable). Do not whitelist business-critical fields.

Variable pool and pre/post scripts are also on this page. Requests reference variables with `{{name}}`; extraction supports `json_path` and `regex` and writes results back into the pool. CSV data drive is available when the same collection must run with several sets of variables.

## 4. Read the report

Watch four things: status code, response time, assertion result and failure category. Each failure carries a **fix-hint** link to the relevant troubleshooting section.

CLI equivalent:

```bash
python -m qa_toolkit.cli run collection.yaml --json-out results.json --junit out.xml
python -m qa_toolkit.cli replay demo.har --base-url https://dev.example.com \
  --noise-field data.createdAt --junit replay.xml
```

`--junit out.xml` is ready for CI to consume.

## 5. Archive and reuse

| Goal | Action |
| --- | --- |
| Reuse next time | Click **💾 Save collection** |
| Version it in Git | Click **📦 Export collection directory (Git-friendly YAML)** |
| Package every artifact | `python -m qa_toolkit.cli bundle-report results.json --trace-policy failed` |

`--trace-policy` has three values: `all` (default, keep everything), `failed` (keep traces only for failed / errored / retried / flaky cases), `none` (no attachments). HTML, JUnit and the result JSON are always bundled.

## Common pitfalls

- **Endpoint count is 0 after import**: the format was not recognized. Check for a BOM-prefixed pseudo-JSON, and make sure a HAR file is a standard capture export.
- **Everything returns 401**: check whether auth self-healing is on, then whether the token in the variable pool expired.
- **Report body is truncated**: by design. The full version is in the attachment (see step 3).
- **Pre/post script rejected**: scripts use a restricted DSL, not arbitrary Python. See the sandbox notes in DESIGN.
- **Noise field had no effect**: paths must follow the actual nesting in the expected response, e.g. `data.items.*.id`. Unmatched paths produce a warning. The config is written to `interface_manifest.json`; regenerate artifacts after changing it.

## Related docs

- [Single-file offline report viewer](report-viewer.md)
- [Full manual](../../MANUAL.md)
- [Security sandbox for pre/post scripts](../../DESIGN.md)
