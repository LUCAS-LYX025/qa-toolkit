# Reporting security issues

[简体中文](docs/security.zh-CN.md) · **English**

## How to report

For credential exposure, authorization bypass, arbitrary code execution, or vulnerabilities in the security-testing tools themselves, do not post exploitable details in public issues or Discussions.

Report privately through GitHub: open the repository's **Security** tab and choose **Report a vulnerability** ([open the form](https://github.com/LUCAS-LYX025/qa-toolkit/security/advisories/new)). If you can't use GitHub, open a private message to the maintainer through the repository.

Include the affected version or commit, operating system, how you run the app (local source / Docker image / Streamlit Cloud), minimal reproduction, impact, and sanitized logs. Test in an isolated environment you control. Do not access other people's machines, workspaces or data, and do not upload real tokens, passwords, databases or complete sessions.

## How reports are handled

After confirming impact, maintainers fix the issue on a private branch and run the relevant regressions — currently 1280 `pytest` cases plus browser end-to-end checks for key flows. Impact and upgrade guidance are published with the release once the fix ships. This policy does not promise a response deadline or long-term support for old versions.

## Deployment guidance

This is a local-first Streamlit application with no backend service:

- Run locally or from the published Docker image. There is no account system or server-side storage.
- Keep API keys in `.streamlit/secrets.toml` (local) or the Streamlit Cloud backend — never in code or public repos. The repository only ships `secrets.toml.example`.
- The Cloud demo uses ephemeral instances; don't upload sensitive data there, and download outputs when done.
- The security-testing tools (API baseline, mobile package static scan, web scan) are baseline self-checks. Use them only against targets you're authorized to test; automated scans don't replace manual security testing.
- Generated test cases are drafts — review business rules and edge cases yourself. Don't start high-concurrency load tests in Streamlit; verify a small run first.
- Template parameters and replay noise fields are pure declarative data: template parameters are injected as prompt text and never executed; noise fields only affect response comparison and never trigger extra requests. Both are validated by allow-lists (reserved keys rejected, regular expressions capped at 128 characters), so they don't become a code-execution path.
- Report zip reverse-render (`report-from-zip`) reads `results.json` and traces in memory with size/count guardrails and never extracts to disk. `--anonymize` writes its mapping outside the zip with mode 600, and anonymized bundles omit raw trace attachments so real case names can't bypass redaction.
- The user settings layer (`workspace/settings.json`) only overrides known keys and warns on unknown ones; writes go through a temp file plus atomic replace, back up the previous file first, and tighten permissions to owner-only.
- iframe auto-sizing must bind to the content box, not the iframe's own height: in issue #598 the sidebar author card used `documentElement.scrollHeight` plus `ResizeObserver`, creating a positive-feedback loop that grew the iframe to tens of thousands of pixels and pushed action buttons out of the viewport (they looked unresponsive). Height now comes only from the content area with a hard cap and idempotent guard; the image tool's interactive cropper is also off by default in favor of numeric adjust. This is an availability risk — no data exfiltration or code execution is involved.
- BI calculated metrics use a recursive AST allowlist: only field names, numbers and `+ - * / ()` are accepted. Function calls, attribute access, subscripts, booleans and conditional expressions are rejected; division by zero yields `NaN`. No `eval` and no extra runtime. The log import's gzip/zip decoding uses the standard library only, never fetches remote content and never extracts archives to disk; note that there is **no decompressed-size cap** yet, so only import archives you trust and check their size first.
- Text comparison's ZIP file view is a separate, bounded path: at most 100 files, 200 KB per file and 2 MB total uncompressed, with path traversal, drive letters, symlinks and encrypted entries skipped; glob filters are capped at 200 characters. JSON structural diff falls back to line/word diff on parse errors, oversized text or node/depth budget overruns — it never claims semantic equality without a successful parse. Inline word highlights and side-by-side HTML escape all dynamic text before rendering, so pasted scripts are displayed as text.
- Word-counter readability is deliberately local and bounded: syllable counting keeps only ASCII `a-z`, truncates tokens to 64 characters and never evaluates input. English readability scores are marked unavailable for non-English text instead of producing a misleading grade. Social platform checks count Unicode characters locally only — X and SMS weigh CJK characters more heavily in reality, so "fits" is an estimate and must not be read as a platform guarantee. No text is uploaded and no external API is called.
- Crypto tools stay entirely client-side. Smart decode is a bounded BFS over eight fixed reversible operations (20,000 input characters, depth 5, 12 candidates, 96 attempts, 2 seconds) and never executes decoded content — no Brainfuck, no hash cracking. Plaintext confidence is a heuristic and always asks for human review; the crib is a literal substring rather than a user-supplied regex, so there is no ReDoS path. Recipe JSON exports operation names only, never input or secrets. Keyfiles are capped (256 KB each, 2 MB total, at most 3) and the password is capped at 4096 bytes; credentials are combined with length prefixes and compressed by PBKDF2-HMAC-SHA256 (100k rounds) before the final KDF, never by a fast password hash. PIM/keyfile support is a local KDF drill only: it is not compatible with VeraCrypt containers and makes no hidden-volume or deniability claim; a forgotten PIM is as damaging as a forgotten password.
- JSON repair is a bounded character scanner, not an evaluator: input is capped at 200,000 characters, at most 12 repair steps and 1,000 edits per transform, and the repaired text must still pass the standard-library parser. Valid JSON takes the strict fast path and is never rewritten by heuristics. Repair is explicitly marked as heuristic and never claimed semantically equivalent; the UI lists every action for human review. JSON search uses substring matching on keys and scalar values with 100-result / 20,000-node caps instead of user-supplied regular expressions, avoiding ReDoS. Array-order-insensitive comparison uses canonical-key buckets (a bounded multiset match) rather than nested loops. Local uploads accept UTF-8 text only within the same 200,000-character cap; there is no URL loading and no external API call.

## Dependency audit record

Dependencies are managed in three layers (`requirements-core.txt` / `requirements-ui.txt` / `requirements.txt`), and `pyproject.toml` keeps its default deps plus `ui` / `dev` extras in sync with those lists. All are pinned to exact versions except `Pillow` / `regex`, which use minimum-version constraints (`>=`). The Streamlit stack is pinned to `streamlit==1.65.0`, `pandas==2.3.3`, `numpy==2.2.6` and `pyarrow==25.0.1`, which avoids component/table incompatibilities and covers published security advisories.

On 2026-12-02 we handled 26 Dependabot alerts: 8 packages still in the lists were upgraded to the highest patched version for their advisory (`requests` / `urllib3` / `cryptography` / `pycryptodome` / `streamlit` / `pyarrow` / `pymysql` / `pytest`), and the 2 packages behind other alerts (`mysql-connector-python` / `tqdm`) had already been removed. `SECURITY_VERSION_FLOORS` in `tests/test_engineering_baseline.py` locks the minimum versions so a downgrade can't reintroduce a vulnerability; `.github/dependabot.yml` opens weekly PRs for dependencies and GitHub Actions.

Every tool went through a dedicated audit covering correctness, security, robustness, usability and extensibility (ReDoS, timeout protection, Unicode correctness, sensitive-field masking and more). Findings and fixes are recorded in [QA_AUDIT_REPORT.md](QA_AUDIT_REPORT.md).

The regex tester's "Expression explained" panel is a pure string scanner: it never calls `re.compile`, so malformed input cannot trigger regex backtracking and is described instead of raising. Every dynamic fragment (token text and hover detail) is HTML-escaped before being rendered with `unsafe_allow_html`, so a pasted expression cannot inject markup. Example-based generation keeps the same input caps and full-match validation as before; repeated-substring quantification only fires on a shortest unit that fully covers the input.

Re-run dependency audits before each release; advisory data changes over time. Tests must pass in full before a tag is pushed.
