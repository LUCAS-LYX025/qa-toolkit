# Single-file offline report viewer

The viewer is not "one more page" — it solves **how a report is delivered**: one HTML file with all data inlined, so it opens with a double-click even offline. The rendering layer is written in TypeScript (`web/report-viewer/`); the built artifact ships with the package, so the person opening the report does not need Node.

## When to use it

| Situation | What to do |
| --- | --- |
| Send the report to a group chat, copy it to a USB stick, attach it to an email | Generate a single HTML file; the recipient double-clicks it |
| Failed cases need execution context | Pass `--attachments` to inline the trace directory too |
| API tests need UI-test-style replay | Expand a case to see the four-stage trace |

## Generate

First run the API automation and save the result as JSON:

```bash
python -m qa_toolkit.cli run collection.json --json-out results.json
```

Then build the viewer:

```bash
python -m qa_toolkit.cli report-viewer results.json --output report.html --attachments traces/
```

`--attachments` is optional and points to the directory holding `*_trace.json` files. Without it, only traces already present in the result JSON are shown. `bundle-report` also includes `report_viewer.html` automatically.

## What to look at

After opening `report.html`:

1. **Filter by status**: isolate failed cases first; don't scroll through hundreds of passes.
2. **Search by text/tag**: locate a case by name, path or tag.
3. **Expand one case**: you get the assertion list plus timing and summaries for the four stages — **setup / request / assertion / teardown**. Error reasons and per-assertion detail live here.
4. **Fix hints**: failed items carry links to the matching troubleshooting section.

This is the "what actually happened at that moment" replay capability for API tests.

## Why a single file

| Traditional report | Here |
| --- | --- |
| HTML plus a pile of JS/CSS files — miss one and the styling breaks | CSS, scripts, result JSON and traces are all inlined |
| Needs a server or a backend | Pure static file; double-click to open, no service involved |
| The reader must install build tooling | The built artifact is committed; zero Node for everyday use |

## Build (maintainers only)

```bash
node web/report-viewer/build.mjs
```

Requires Node ≥ 22.6, with zero npm dependencies (Node's built-in `stripTypeScriptTypes` plus `vm.Script` validation). CI runs a build-time XSS self-check: it feeds malicious payloads in and fails the build if escaping breaks.

## Related docs

- [API automation](api-automation.md)
- [Full manual](../../MANUAL.md)
- [Operation demo: filter failures and expand the four-stage trace](../SCREENSHOTS.md#81-single-file-offline-report-viewer)
