# Reporting security issues

[简体中文](docs/security.zh-CN.md) · **English**

## How to report

For credential exposure, authorization bypass, arbitrary code execution, or vulnerabilities in the security-testing tools themselves, do not post exploitable details in public issues or Discussions.

Report privately through GitHub: open the repository's **Security** tab and choose **Report a vulnerability** ([open the form](https://github.com/LUCAS-LYX025/qa-toolkit/security/advisories/new)). If you can't use GitHub, open a private message to the maintainer through the repository.

Include the affected version or commit, operating system, how you run the app (local source / Docker image / Streamlit Cloud), minimal reproduction, impact, and sanitized logs. Test in an isolated environment you control. Do not access other people's machines, workspaces or data, and do not upload real tokens, passwords, databases or complete sessions.

## How reports are handled

After confirming impact, maintainers fix the issue on a private branch and run the relevant regressions — currently 749 `pytest` cases plus browser end-to-end checks for key flows. Impact and upgrade guidance are published with the release once the fix ships. This policy does not promise a response deadline or long-term support for old versions.

## Deployment guidance

This is a local-first Streamlit application with no backend service:

- Run locally or from the published Docker image. There is no account system or server-side storage.
- Keep API keys in `.streamlit/secrets.toml` (local) or the Streamlit Cloud backend — never in code or public repos. The repository only ships `secrets.toml.example`.
- The Cloud demo uses ephemeral instances; don't upload sensitive data there, and download outputs when done.
- The security-testing tools (API baseline, mobile package static scan, web scan) are baseline self-checks. Use them only against targets you're authorized to test; automated scans don't replace manual security testing.
- Generated test cases are drafts — review business rules and edge cases yourself. Don't start high-concurrency load tests in Streamlit; verify a small run first.

## Dependency audit record

`requirements.txt` pins 37 of 38 dependencies to exact versions; `Pillow` and `regex` use minimum-version constraints (`>=`) for compatibility. The Streamlit stack is pinned to `streamlit==1.50.0`, `pandas==2.1.4`, `numpy==1.26.3`, `pyarrow==17.0.0` to avoid component/table compatibility issues.

Every tool went through a dedicated audit covering correctness, security, robustness, usability and extensibility (ReDoS, timeout protection, Unicode correctness, sensitive-field masking and more). Findings and fixes are recorded in [QA_AUDIT_REPORT.md](QA_AUDIT_REPORT.md).

Re-run dependency audits before each release; advisory data changes over time. Tests must pass in full before a tag is pushed.
