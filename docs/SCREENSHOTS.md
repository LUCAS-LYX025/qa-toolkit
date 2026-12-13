# Interface and feature demos

This page walks through all 17 tools of QA Toolkit using **real screenshots and animations captured from a running instance**. Each entry answers three questions: **what it does, how to use it, what to look at**.

> All material was captured from a locally running instance, not from mockups.
> Animations are WebP — they play directly in a browser or Markdown preview, no plugin needed.
> Assets live in two places: animations in [`images/`](images/), historical screenshots in [`../assets/images/screenshots/`](../assets/images/screenshots/).
> To reproduce, start the app with [README quick start](../README.en.md#quick-start) and follow the steps below.
> 中文版见 [界面与功能演示](SCREENSHOTS.zh-CN.md)。

---

## Contents

- [1. Getting in: find and switch tools](#1-getting-in-find-and-switch-tools)
- [2. Test design](#2-test-design)
- [3. API-related](#3-api-related)
- [4. Logs and data](#4-logs-and-data)
- [5. Text and content](#5-text-and-content)
- [6. Everyday engineering tasks](#6-everyday-engineering-tasks)
- [7. Verification workflow and human sign-off](#7-verification-workflow-and-human-sign-off)
- [8. Special features in depth](#8-special-features-in-depth)
- [About the demos](#about-the-demos)

---

## 1. Getting in: find and switch tools

**What it does**: All 17 tools live behind one entry point. No commands to memorize, no dozen browser tabs — switching tools takes one click.

**How to use it**:

1. On startup you land in the **Data generator** workspace.
2. Two ways to switch:
   - **Card switch**: in the **🚀 Available tools** area, click any card to jump straight into that tool.
   - **List switch**: click **Expand tool list** to lay out all 17 cards; click **Collapse tool list** to show only the current tool again.
3. To see just the current workspace without the cards, click **Show current workspace only**.
4. The top-left sidebar switches the UI language (Simplified Chinese / English); tool behaviour is unaffected.
5. The **⚡ Quick actions** bubble at the bottom right is always available, no matter where you've scrolled.

**What to look at**: The animation shows "browse the 17 tool cards → enter a tool → expand the tool list". Once you enter a tool the page switches to workspace mode and the cards collapse automatically, so you don't have to keep scrolling back down.

![Entering the platform and switching tools](images/demo-navigate-en.webp)

> Same flow in the Chinese UI: [`demo-navigate.webp`](images/demo-navigate.webp).

---

## 2. Test design

### 2.1 Data generator

**What it does**: Generates test data — names, phone numbers, ID numbers, addresses, emails, UUIDs, orders, employee records — so you don't have to hand-write it or copy random values off the web.

**How to use it**:

1. Pick a **locale** (Simplified Chinese / Traditional Chinese / English); it decides the corpus for names and addresses.
2. Pick a **generation mode**:
   - **Faker advanced generator** — realistic structured data. First choose a **data category** (person, address, internet, …), then a **concrete type** (random name, phone number, ID number…), then the **count**.
   - **Basic data generator** — individual fields such as random strings, passwords, UUIDs, emails, phone numbers and addresses.
3. Leave the **random seed** empty for a different result every time; set a fixed seed to reproduce the same batch — useful for regression.
4. Click **🎯 Generate data**.
5. Click **📋 Copy result** to paste straight into a case, or **⬇️ Download result** to save a file.

> The animation stops at "basic generation → copy or download". For **unique / empty-by-ratio / rule-filtered values**, the post-generation **quality check**, **JSONL / Alpaca / ShareGPT exports** and **field-template validation**, see [MANUAL chapter 2](../MANUAL.md#2-数据生成工具).

**What to look at**: The animation shows "choose category and type → set count → generate → five names appear → copy or download". The orange dot marks the click position.

![Data generator: count changed to 8 and 8 names generated](images/demo-data-generator.webp)

<details>
<summary>Static screenshot: full data generator page</summary>

![Data generator](../assets/images/screenshots/02_data_generator.png)

</details>

### 2.2 Test case generator

**What it does**: Turns requirement text, requirement screenshots and API docs into a first draft of test cases, with requirement-to-case tracing and change diffing. It removes the "type each case into Excel by hand" step.

**How to use it**:

1. There are four tabs; follow them in order: **Requirement input → Generation config → Result export → Trace & Diff**.
2. On **Requirement input**, paste the raw requirement, or upload a screenshot and click **Start OCR** to extract the text from the image.
3. Fill in **Module / page**, **Business rules / field constraints** and **Acceptance criteria / success conditions** — the more specific these are, the less generic the generated cases.
4. Not sure how to write them? Click **Load sample** to see a complete requirement input.
5. On **Generation config**, pick a model. Without an API key choose the **free demo** tier: it runs the whole flow so you can decide whether to bring your own model.
6. Click **Generate test cases**. When it finishes, go to **Result export** to download Excel / CSV / Markdown / JSON.
7. If the requirement changes, return to **Trace & Diff**, click **Analyse changes**, and see only the new and affected cases.

**What to look at**: The export tab shows cases grouped by module; the trace tab shows the mapping from requirement items to cases, and which requirements have no coverage yet.

![Test case generator: sample requirement loaded and switched to generation config](images/demo-case-generator.webp)

> The animation goes up to "load sample → generation config". Clicking **Generate test cases** is what actually produces the case table, and that step needs model credits.
>
> The new "template parameters (JSON)" and "generation quality check" are not re-recorded: the former lives in the Generation config tab, the latter in Result export. See the [MANUAL](../MANUAL.md) for the exact steps.

<details>
<summary>Static screenshot: test case generator</summary>

![Test case generator](../assets/images/screenshots/03_test_case_generator.png)

</details>

### 2.3 Defect performance analysis

**What it does**: Computes defect turnaround time and SLA. Who reported it, who fixed it, how long it sat, how many times it breached — all on one consistent basis instead of someone counting rows in Excel.

**How to use it**:

1. Choose a source: ZenTao database, ZenTao proxy, JIRA, TAPD or Yunxiao, and fill in the connection details.
2. Choose the period and the grouping dimension (by person / project / priority).
3. Run the analysis and export the result to CSV.

**What to look at**: Three columns matter most — average handling time, overdue count, throughput per person. Re-run the same data with a different grouping to find which stage is the bottleneck.

![Defect performance analysis: data source connection config expanded](images/demo-defect-performance.webp)

> The animation goes up to "data source connection config". Real results require connecting to one of JIRA / TAPD / Yunxiao / ZenTao.

<details>
<summary>Static screenshot: defect performance analysis</summary>

![Defect performance analysis](../assets/images/screenshots/08_defect_performance.png)

</details>

---

## 3. API-related

### 3.1 API automation testing

**What it does**: Turns API documentation into runnable test scripts, then executes them and produces a report. This is the longest chain in the toolkit: import → generate → execute → report → archive.

**How to use it**:

1. Import an API document. Drag-and-drop upload is supported, 50 MB per file, formats including XLSX / XLS / JSON / HAR / BRU / TXT / MD / YAML / YML; you can also paste a Curl command directly.
2. If you have no document and just want to try it, click **🧬 JSONPlaceholder** or **👥 ReqRes** for a built-in example. Three numbers update immediately: **current endpoint count**, **source**, **execution mode**.
3. In **Step 2: preview endpoint list**, expand each endpoint and check the method, path, request body and expected status code. Don't skip this — the quality of the generated cases depends entirely on how carefully you check here.
4. Once the list looks right, continue to generation and execution. After the run, read the report: status codes, response times, assertion results, failure categories.
5. To reuse it later, click **💾 Save collection**; to version it in Git, click **📦 Export collection directory (YAML, Git-friendly)**.
6. From the CLI: `qa-toolkit run collection.json --junit out.xml`, and CI consumes the JUnit file directly.

**What to look at**: The animation shows "click the built-in JSONPlaceholder example → 4 endpoints imported automatically → preview the endpoint list → see the two exits, save collection and export YAML".

![API automation: JSONPlaceholder imported and 4 endpoints previewed](images/demo-api-automation.webp)

> The animation goes up to "import and preview the endpoint list". Generating scripts, executing and reading the report are later steps.
>
> The new "replay noise fields" are not re-recorded: they live in Step 3 and tell HAR replay to ignore timestamps / random IDs. See the [API automation deep dive](tools/api-automation.md).

<details>
<summary>Static screenshot: API automation testing</summary>

![API automation testing](../assets/images/screenshots/05_api_automation.png)

</details>

### 3.2 API development helpers

**What it does**: A seven-piece set for developers — standardized doc export, API health check, version change analysis, regression checklist, assertion templates, a mock service, and debug snippets in multiple languages.

**How to use it**:

1. Import an API document (XLSX / JSON / YAML and more).
2. Click the function you need. The most used is **API health check** — it flags missing field descriptions, uncovered status codes, parameters without examples, and similar problems.
3. **Assertion template generation** offers presence / standard / strict levels; pick by how critical the endpoint is.
4. **Debug snippet generation** supports seven languages — copy and go.

**What to look at**: The issue list in the health-check report, and the added / removed / modified endpoint comparison in change analysis.

![API dev tools: OpenAPI uploaded and 7 issues found](images/demo-api-dev-tools.webp)

<details>
<summary>Static screenshot: API development helpers</summary>

![API development helpers](../assets/images/screenshots/04_api_dev_tools.png)

</details>

### 3.3 API performance testing

**What it does**: Lightweight load testing. It doesn't replace JMeter — it lets you get a credible set of percentiles within five minutes when you have no load-test environment.

**How to use it**:

1. Check the **pre-test status dashboard** first: target address, concurrency and duration must be correct.
2. Follow three steps: configure the endpoints → set concurrency and duration → run. Multiple endpoints can run sequentially and be parameterized from CSV.
3. Read the report afterwards, focusing on P50 / P90 / P95 / P99 rather than the average — an average of 200 ms with a P99 of 3 s is far more common than people think.

**What to look at**: The percentile curve plus the transaction aggregation table. Where P99 clearly spikes is usually where the bottleneck is.

![API performance: test plan and thread group config loaded](images/demo-api-performance.webp)

> The animation goes up to "test plan tree and thread group config". The percentile report appears only after importing endpoints and doing a trial run.

<details>
<summary>Static screenshot: API performance testing</summary>

![API performance testing](../assets/images/screenshots/06_api_performance.png)

</details>

### 3.4 API security testing

**What it does**: A pre-release baseline check in four parts: API documentation security baseline, static scanning of mobile packages (APK / IPA / APPX), MobSF integration (advanced), and web-site baseline scanning.

**How to use it**:

1. Choose the check type. For an API baseline import an API document; for a mobile scan upload the install package.
2. Start the scan and wait for the result.
3. Export the report as Markdown / JSON / CSV / PDF and paste it straight into your release checklist.

**What to look at**: The risk list grouped by severity, with a reproduction suggestion for each item.

> **Scope note**: This tool performs **active baseline checks only** (missing security headers, weak TLS, plaintext credentials, …). It does no penetration testing and no vulnerability exploitation. See the [security policy](security.zh-CN.md) (Chinese).

![API security: sample loaded and 2 endpoints parsed](images/demo-api-security.webp)

> The animation goes up to "parse endpoints + choose scan scope". The risk list requires clicking **Start scan** and connecting to a real target.

<details>
<summary>Static screenshot: API security testing</summary>

![API security testing](../assets/images/screenshots/07_api_security.png)

</details>

---

## 4. Logs and data

### 4.1 Log analysis

**What it does**: Turns tens of thousands of log lines into something readable — automatic format detection, level distribution and per-minute histogram, label facets, status-code distribution, IP origins, top-N slow endpoints, deduplicated exception stacks and configurable alert thresholds.

**How to use it**:

1. Import a log (common formats are detected automatically; .gz / .zip archives are unpacked for you), or paste a snippet directly.
2. Use combined filters to narrow to what matters, e.g. "level = ERROR and path contains /order".
3. For finer filtering, open **Advanced filters** or the CSV / JSON filter; save the condition as a named preset for reuse.
4. Check the level histogram and label facets in **Insights**, then export the result to CSV for a second pass of analysis.

**What to look at**: Start with the format badge and level statistics to judge severity, then the level histogram to spot error spikes, label facets to find the dominant service/component, then status codes and endpoint distribution to locate the module — the same exception appearing 3,000 times and 3 times are completely different priorities.

![Log analysis: sample loaded and overview / insights switched](images/demo-log-analysis.webp)

> The animation stops at "sample loaded and overview / insights switched". The format badge is on the overview page after import, saved filters live in **Filter**, and the level histogram, label facets and alert thresholds live in **Insights**. Archive import and thresholds are not re-recorded; see [MANUAL.md](../MANUAL.md).

<details>
<summary>Static screenshot: log analysis</summary>

![Log analysis](../assets/images/screenshots/12_log_analysis.png)

</details>

### 4.2 JSON tools

**What it does**: Repair the broken JSON a model handed you, then format it, inspect structure, search fields, compare documents and run JSONPath queries — all in one page.

**How to use it**:

1. Paste JSON into the parse tab. Syntax is checked locally as you edit; strict mode rejects NaN / Infinity, and JSONL can be parsed line by line.
2. If parsing fails, click **🛠️ Repair JSON** and read the itemized repair trail before accepting it. Valid JSON takes the strict fast path and is never rewritten.
3. **✨ Format** offers 2 / 3 / 4 spaces, Tab or compact output. The result area shows structure stats, a tree view and substring search. You can also upload a local UTF-8 file (up to 200,000 characters).
4. In the compare tab, open **Comparison options** to ignore surrounding whitespace, case or array order, or to compare structure only. Use the diff filter to switch between "only in JSON1", "only in JSON2" and "value/type differences".
5. In the query tab, enable **Live query** to run as the input or expression changes; otherwise click **Run query**.

**What to look at**: The repair trail matters more than the final value — it is easy to miss a semantic change such as `True` becoming `true`. In comparison, watch the difference count and the three buckets; if differences remain after ignoring array order, an element is likely genuinely missing. With live queries, read the match count together with the expression.

![JSON tools: JSON pasted and parsed](images/demo-json-tools.webp)

> The animation stops at "JSON pasted and parsed". Repair, structure stats and search, comparison options with filtering, and live queries are new this round and are not recorded yet; follow the numbered steps above in the tool.

<details>
<summary>Static screenshot: JSON tools</summary>

![JSON tools](../assets/images/screenshots/10_json_tools.png)

</details>

### 4.3 BI data analysis

**What it does**: Verify data without writing SQL. Upload a result set, diagnose quality issues, inspect trends and distributions, then tune the charts with global filters and calculated metrics until they are report-ready.

**How to use it**:

1. Upload CSV / Excel / JSON (pick a worksheet for Excel) and click "Start loading data".
2. Check "Scenario insights" and "Quality diagnosis" first; clear out nulls and duplicates.
3. Open "Charts & export → Chart workbench": set global filters, add a calculated metric (for example `revenue / orders`), then pick the chart type and X/Y axes.
4. Save the current setup as a named preset; several presets can be rendered as one dashboard. Enter a non-zero bound to enable a metric alert.
5. Use field X-Ray to see a column's type, missing rate, top 5 values and recommended chart, then export the report.

**What to look at**: Whether field detection is right — if a date is read as a string or a number as text, every downstream chart is wrong. Then check that the row count after global filters matches your expectation. Metric alerts compare the aggregated average, not individual rows.

![BI analysis: data uploaded and charts loaded](images/demo-bi-analysis.webp)

> The animation stops at "data uploaded and charts loaded". Global filters, calculated metrics, presets and dashboards live in "Charts & export → Chart workbench" after loading data; calculated metrics accept field names and arithmetic only, and hostile expressions are rejected.

<details>
<summary>Static screenshot: BI data analysis</summary>

![BI data analysis](../assets/images/screenshots/18_bi_analysis.png)

</details>

---

## 5. Text and content

### 5.1 Text diff

**What it does**: Compares two versions of a config, two response bodies, two revisions of a document — line by line and word by word. It also computes **inline similarity**, telling you how much of a line changed.

**How to use it**:

1. Paste text into the left and right panes, or upload files on each side (TXT / MD / JSON / CSV / LOG / YAML / YML / DOC / DOCX, 50 MB per file).
2. Don't have data ready? Click **Load sample** and the right side is filled with a modified API response.
3. Results refresh **in real time** — there's no "start comparison" button.
4. Six tabs on top: **Overview** (counts, structural equivalence), **Line diff** (change table plus group navigation), **Word highlight** (fine-grained inline changes), **Structural diff** (JSON paths), **File compare** (two ZIP manifests), **Export** (Markdown / unified diff / diff CSV / JSON).
5. **Diff type** lets you keep only additions or only deletions — when changing a config you usually care only about what was added.
6. Use **Jump to change group** or the previous / next buttons to narrow the scope, then enable **Inline word highlight**; check **Show side-by-side context** if you need unchanged lines.
7. With JSON on both sides, open **Structural diff** and read the structural equivalence verdict. To compare two ZIPs, open **File compare**, upload both files, click **Start file compare** and optionally filter names with a glob pattern.
8. Click **⇄ Swap sides** to exchange the baseline and comparison text.

**What to look at**: The animation shows "load sample → right side auto-filled with modified text → switch to line diff → three differences with line numbers, original text, comparison text and inline similarity (0.867 / 0.923 / 0.571)".

![Text diff: line diff and word-level highlight](images/demo-text-diff.webp)

> The animation covers "load sample → line diff → three changes". The new change-group navigation, inline word highlight, structural diff and ZIP file compare are not recorded: navigation and the two checkboxes live inside the **Line diff** tab; **Structural diff** and **File compare** are separate top-level tabs.

<details>
<summary>Static screenshot: text diff</summary>

![Text diff](../assets/images/screenshots/09_text_compare.png)

</details>

### 5.2 Regex tester

**What it does**: The place to tune regular expressions — live matches, groups and replacement previews. It also works backwards: give it a few examples to generate an expression, or translate an expression into code in seven languages. Use **Expression explained** to understand someone else's regex token-by-token.

**How to use it**:

1. Five tabs on entry: **Expression test**, **Code generation**, **Example inference**, **Field extraction wizard**, **Expression explained**.
2. In **Expression test**, the top **Predefined patterns** area has common expressions — pick one and click **Load pattern** to fill the input.
3. If you have a concrete scenario, choose **QA scenario example** (e.g. "extract fields from an API response") and click **Load sample** to fill both the expression and the test text.
4. Tick the run options: global match, ignore case, multiline, dot matches newline. For a quick replacement check, tick **Enable replacement preview** and fill in the replacement text.
5. Click **Run regex test**.
6. **Recent expressions** remembers what you've tuned — click **Apply recent** to bring it back.
7. To understand a regex, open **Expression explained**: paste one or click **Use test-page expression**, then read the plain-language breakdown per token; colored badges show details on hover, with a syntax cheat sheet and engine-difference notes. Bring it back to the test tab in one click.

**What to look at**: The animation shows "choose a QA scenario example → load sample → run → read the results". Six numbers are reported: match count, unique values, capture groups, named groups, elapsed time, pattern; below them a highlight preview shows exactly where each match landed.

![Regex tester: sample loaded, run, stats and highlights](images/demo-regex-tester.webp)

<details>
<summary>Static screenshots: regex tester / field extraction wizard</summary>

| Regex tester | Field extraction wizard |
| --- | --- |
| ![Regex tester](../assets/images/screenshots/11_regex_tester.png) | ![Field extraction wizard](../assets/images/screenshots/19_regex_field_extractor.png) |

</details>

### 5.3 Word counter

**What it does**: Character, word and paragraph counts, word-frequency analysis, duplicate-line diagnosis, English readability scores and social channel character checks. Useful for writing docs, proofreading copy, spotting repeated content and sizing copy before publishing.

**How to use it**:

1. Paste text or upload a file.
2. Read the core metrics: total characters, characters without spaces, words, lines, paragraphs.
3. For detail, look at top-N word frequencies and the duplicate-line list.
4. Open the "Readability & channels" tab for three English scores, three reading-speed tiers and six platform allowances.
5. Export the result in the format you need.

**What to look at**: Duplicate-line diagnosis is the most useful part — copy-pasted repeated paragraphs are hard to spot by eye, and here they're listed in one go. In the channel table watch the "remaining" column, not just "OK": X and SMS weigh CJK characters more heavily, so the allowance here is only an estimate.

![Word counter: stats and details after loading a sample](images/demo-word-counter.webp)

> The animation stops at "stats and details after loading a sample". The new "Readability & channels" tab is not recorded: load the sample and open that tab to see the three English scores, three time tiers and six platform allowances.

<details>
<summary>Static screenshot: word counter</summary>

![Word counter](../assets/images/screenshots/13_word_counter.png)

</details>

---

## 6. Everyday engineering tasks

These four tools have one thing in common: none is individually complex, but every time you need one you have to go hunting for a website — and then worry about whether your data was uploaded there.

### 6.1 Time processor

**What it does**: Timestamp ↔ date conversion, interval calculation and date arithmetic, plus **semantic time** — turning "3 days ago" into plain language, telling "1 month" from 30 days, and checking which ISO week a date belongs to. Cross-timezone conversion and questions like "the third working day of next month" are answered in one place.

**How to use it**:

1. Pick a sub-tool from the list at the top (timestamp conversion, date arithmetic, interval calculation, …).
2. Fill in the inputs. For timestamps, check seconds vs milliseconds — being off by three orders of magnitude is the most common mistake.
3. For a fixed timezone, select it explicitly rather than relying on the machine's local timezone.
4. For relative time, calendar periods, strict parsing or ISO weeks, open **Advanced → Semantic time** and pick a semantic mode before entering a value.

**What to look at**: Results give both a human-readable time and the raw value. For bulk conversions, check the first two rows before copying the rest. In semantic time, mind two traps: relative months/years are approximated at 30/365 days (English results carry "about"), and strict parsing requires an exact match — non-zero-padded dates are rejected.

![Time processor: current time entered and converted to date-time](images/demo-time-tools.webp)

> The animation goes up to "timestamp/date conversion". **Advanced → Semantic time** is not in the animation: open that tab in the advanced area, pick relative time or a calendar period, and the result appears.

![Time processor](../assets/images/screenshots/14_time_processor.png)

### 6.2 Crypto tools

**What it does**: Base64, MD5, SHA, RSA, URL encoding, HTML escaping, Unicode and Hex, plus Smart decode, a recipe pipeline, Auto Bake and PIM/keyfile derivation. **Everything is computed locally**; keys and plaintext never leave your machine.

**How to use it**:

1. Encoding: filter operations with the search box, pick encode/decode; enable Auto Bake so results refresh as you type.
2. Smart decode: paste multiply-encoded text, optionally add a crib substring, click "Auto decode" and inspect confidence plus the decode chain.
3. Recipe pipeline: choose up to 6 steps, click "Run recipe" and compare every intermediate; export the JSON recipe to share with a teammate.
4. Digest & KDF: digest/HMAC can auto-run; PBKDF2 supports PIM conversion (`15000 + PIM x 1000`) and up to 3 keyfiles.
5. For RSA, fill in the public or private key, keeping the line breaks intact; the private key stays hidden by default.

**What to look at**: Judge encoding by output length — Base64 is roughly 4/3 of the input, MD5 is a fixed 32-character hex string. For Smart decode, watch confidence and the decode chain first; confidence is not a security proof and needs human review. For PBKDF2, confirm the iteration count and keyfile count match the agreement. Full parameters and limits are in [MANUAL.md](../MANUAL.md).

> The existing animation only reaches the Base64 result in Encoding. Smart decode, the recipe pipeline, Auto Bake and PIM switching were **not recorded** in the animation; follow the numbered steps above.

![Crypto tools: text entered and Base64 result produced](images/demo-crypto-tools.webp)

![Crypto tools](../assets/images/screenshots/16_crypto_tools.png)

### 6.3 IP / domain lookup

**What it does**: IP geolocation, domain information, URL parsing and bulk queries, plus a new "IP semantics" tab for subnet math, IP extraction from logs, side-by-side region comparison and WHOIS text parsing. When diagnosing a production issue, querying a batch of IPs at once is far faster than one by one.

**How to use it**:

1. Choose the query type: single IP, bulk IP, domain, URL parsing.
2. In bulk mode, one entry per line — paste and query.
3. Export the result table.
4. For subnet math or log IPs, open "IP semantics": enter `192.0.2.10/24` in subnet calculation, paste whole log lines into extraction, put two five-field records into region comparison, and classify a WHOIS target before pasting its raw record.

**What to look at**: URL parsing returns five parts: scheme, host, port, path and query parameters. A stray `&` or encoded characters in the parameters usually means the upstream concatenation is broken. In region comparison, focus on fields marked as disagreements — if two sources report different cities for the same IP, suspect stale source data before drawing conclusions. WHOIS parsing only reads the text you paste; the page never goes online.

> The animation goes up to "IPv4 conversion". The four new "IP semantics" sub-tabs are not in the animation: open the fifth tab on the IP tool page and follow the steps above.

![IP lookup: IPv4 converted to decimal / hex / binary](images/demo-ip-lookup.webp)

![IP / domain lookup](../assets/images/screenshots/15_ip_lookup.png)

### 6.4 Image processor

**What it does**: Format conversion, target file size, batch image generation, resize, flip, rotate, crop and watermark — 8 editing operations — plus **Image inspection** for attributes, differences, compression trade-offs and upscaling. Blurring a screenshot, batch-converting formats, or checking how much two screenshots differ shouldn't require opening Photoshop.

**How to use it**:

1. Upload an image.
2. Pick an operation and adjust the parameters. Watermarks support position, opacity and font size.
3. Download the result directly; the original isn't overwritten.
4. To check attributes or compare two images, switch to the **Image inspection** tab: the attribute report is immediate; for a difference comparison upload a second image; the quality ladder needs a lossy format; upscaling takes a scale factor.

**What to look at**: After conversion, check the file size and actual dimensions. WebP → PNG grows noticeably; PNG → JPEG turns transparent areas black. These two are the easiest things to miss. In inspection, a difference comparison requires both images to have the same dimensions — a mismatch is reported, never silently resized. PSNR above 40 dB is usually indistinguishable by eye, so read the changed-pixel ratio and difference region alongside it. Upscaling is interpolation plus optional sharpening; it does not create real detail.

![Image processor: format conversion parameters configured after upload](images/demo-image-tools.webp)

> The animation goes up to "configure conversion parameters". Clicking **Start format conversion** produces the result file and the size comparison. The **Image inspection** tab is not in the animation: upload an image, switch to that tab, and the attribute report and difference comparison are available.

![Image processor](../assets/images/screenshots/17_image_processor.png)

### 6.5 Performance semantics

**What it does**: Work out the ramp-up curve and capacity before a load test, then judge Pass/Fail against SLOs afterwards. These four sub-tabs live under "Performance semantics" on the API performance page, inspired by k6 stages/thresholds, Locust load shapes and JMeter aggregate reports.

**How to use**:

1. Open "API performance" and scroll to "Performance semantics".
2. In "Load plan", fill a multi-line curve such as `30s 10 / 1m 20 / 20s 0` and click "Generate load plan". Fill plan B and click "Compare" for a side-by-side view.
3. After a run, open "Threshold gate", enter `p95 < 500` / `error_rate < 1%` and click "Evaluate thresholds" for per-rule verdicts and the overall gate.
4. Open "Report checkup" and click "Check last run", or "Config estimate" to fill concurrency, ramp-up, loops and think time before clicking "Estimate config".

**What to watch**: Peak VUs in the load plan are an instantaneous ceiling; average VUs drive capacity — a big gap means ramp-up dominates. In thresholds, `error_rate < 0.01` means 0.01%, not 1%; use the `%` suffix for the intuitive percent form. In the report checkup, watch P95/average: above 3 signals a long tail, so investigate slow requests rather than the mean. Everything runs on existing numbers and local arithmetic; nothing sends new requests.

> No demo animation was recorded this round; a panel screenshot was added instead. It stops on "Load plan", showing the curve input and the side-by-side comparison entry.

![Performance semantics panel: load plan and comparison entry](../assets/images/screenshots/20_performance_semantics.png)

### 6.6 Security semantics

**What it does**: Run a pre-release security self-check — list the attack surface, rank the findings you already have, set a CI gate, and confirm config secrets aren't in plain text. These five sub-tabs sit at the bottom of the "API security" page, inspired by Strix's phased pentest and evidence validation, Astra's auth-flow coverage and CI gates, and VulnAPI's discover reconnaissance and CVSS grading.

**How to use**:

1. Open "API security" → "API docs", import an API document (e.g. a Postman Collection), then click "Generate security plan" and "Run passive audit" to produce findings.
2. Scroll to "Security semantics" → "Attack surface": optionally fill in a Base URL, click "Generate discovery list", and review candidate exposures and fingerprint hints; a four-stage test plan sits below.
3. Switch to "Risk grading" and click "Calculate risk grades" for per-finding scores and the top level; in "Auth & evidence", click "Check auth-flow coverage" and "Audit evidence sufficiency".
4. In "CI gates", the default `critical = 0 / high = 0 / medium = 2` is ready — click "Evaluate gate"; in "Secret references", click "Audit secret references", then swap in a plain-text token to see the contrast.

**What to look at**: Every path in the discovery list is "to be verified" — it does not mean the exposure exists; confirm each in an authorized scope. Risk scores borrow only the 0-10 CVSS range for local ordering; they are not official scores and don't replace human triage. When "needs evidence" outnumbers "reviewable" in the evidence audit, most automatic findings are placeholders — collect evidence before concluding. Rules like `high = 0` in the CI gate show at a glance whether high-severity findings are cleared. A "possible plain text" verdict in the secret audit means switching to `env:` / `file:` references. All five sub-tabs read only existing results and local text; they never send requests or run attack actions.

> No demo animation was recorded this round; a panel screenshot was added instead. It stops on "Attack surface" and shows the discovery entry and the four-stage plan. An OpenAPI YAML sample was imported first, but "Generate discovery list" was not clicked, so no candidate paths appear yet.

![Security semantics panel: attack surface and four-stage plan](../assets/images/screenshots/21_security_semantics.png)

### 6.7 API collaboration semantics

**What it does**: Pick up a new API document and spend 30 seconds checking whether it is trustworthy and renderable, then line up which languages need examples, how mock dependencies are staged, and finally start a BDD skeleton to fill in assertions. These four sub-tabs sit at the bottom of the "API dev tools" page, inspired by Swagger UI's compatibility matrix, Scalar's multi-language examples, MSW's handler scenario planning and Karate's Gherkin + match assertions.

**How to use**:

1. Open "API dev tools" and scroll to "API collaboration semantics" → "Spec audit": paste an OpenAPI/Swagger document (a 3.1 sample is pre-filled), click "Audit spec dialect", and read the three metrics — dialect, renderability and version.
2. Switch to "Example languages": fill an interface-list JSON array (e.g. `[{"method":"GET","path":"/users/{id}"}]`), choose languages like `curl, requests`, and click "Generate language coverage plan"; if you already parsed a document in another tab, those interfaces are reused automatically.
3. Switch to "Mock scenarios": fill the same interface list, choose `success, empty, error, delay`, optionally set a Base URL, and click "Plan mock scenarios" to see the handler plan count and path-parameter hints.
4. Switch to "Karate skeleton": fill a single interface object plus Examples rows, click "Generate Karate skeleton", and read the Gherkin code with its match assertion hint table.

**What to look at**: When "renderable by Swagger UI" is "No", first check the detected dialect — AsyncAPI, Arazzo and unrecognized text are simply outside the OpenAPI compatibility matrix, not document errors. The language plan count equals interfaces × languages; an odd number usually means an empty or malformed interface list. When "interfaces with path parameters" is above zero, supply example values in the real mock or placeholder paths like `{id}` will never match. The Karate skeleton is only a starting point: the match table lists what to assert, not runnable tests. All four sub-tabs read only local text and existing interfaces — no requests, no mock server, no user-script execution; a `ftp://` Base URL is rejected outright.

> No demo animation was recorded this round; a panel screenshot was added instead. It stops on "Spec audit", showing the pre-filled OpenAPI 3.1 sample and the audit entry.

![API collaboration semantics panel: spec audit entry](../assets/images/screenshots/22_api_dev_semantics.png)

---

## 7. Verification workflow and human sign-off

**What it does**: A tool producing a result is only the first step — you still have to decide whether it can be delivered. The **📚 Run History** on every tool page contains a verification panel: **the machine checks what it can, then a person signs off on the semantic items**.

**How to use it**:

1. Run a tool; the result is recorded automatically in Run History.
2. Open Run History and pick a workflow (general delivery acceptance / test case delivery acceptance / structured data acceptance / API case delivery acceptance).
3. Click **Run verification** to see the evidence — each check item says pass or fail, and why it failed.
4. Fill in the signer and a note, then click **Sign off delivery**.
5. To undo, click **Revoke sign-off** — the audit record remains, it doesn't disappear.

**What to look at**: Every verification report carries an **artifact fingerprint** — the first 16 characters of the SHA-256 of the result text. Months later you can confirm that what you signed is exactly this artifact, not a replacement.

---

## 8. Special features in depth

The sections above go tool by tool. This one singles out two things you don't see everywhere — their value isn't "one more page", it's a different way of doing things.

### 8.1 Single-file offline report viewer

**Why it's special**: The report is **one HTML file** with all test data inlined. Send it to a group chat, copy it to a USB stick, attach it to an email — double-click and it opens, with no server, no external resources and no network. The rendering layer is written in TypeScript (`web/report-viewer/`); the build output ships with the package, so users don't need Node installed.

**How to use it**:

1. When running API automation, add `--json-out` to save the result:

```bash
qa-toolkit run collection.json --json-out results.json
```

2. Generate the viewer. To include the execution trace for failed cases, inline the trace directory too:

```bash
qa-toolkit report-viewer results.json --output report.html --attachments traces/
```

3. Double-click `report.html`. `bundle-report` also includes it automatically when packaging.

**What to look at**: The animation shows "filter to failed cases → expand a case → read the four-stage execution trace". The expanded view gives the error reason, each assertion, and the duration and summary of the setup / request / assertion / teardown stages — API tests can be replayed "what actually happened at the time", just like UI tests.

![Offline report viewer: failed cases filtered and four-stage trace expanded](images/demo-special-report-viewer.webp)

> The data in the animation comes from a real execution of a collection; the viewer itself is pure static HTML and connects to no service when opened.

### 8.2 Verification sign-off and artifact fingerprint

**Why it's special**: A tool producing a result is only the first step — **whether it can be delivered is a separate question**. This splits "machine checks" from "human sign-off": the machine checks the criteria one by one (non-empty result, no placeholders, no plaintext credentials, …), while the person is responsible only for the semantic items. Signing leaves a trace and can be revoked.

**How to use it**:

1. After any tool finishes, open **📚 Run History** at the bottom of the page.
2. Pick a workflow: general delivery acceptance / test case delivery acceptance / structured data acceptance / API case delivery acceptance.
3. Click **Run verification** and check each item — did it pass, and if not, why.
4. Fill in the signer and a note, then click **Sign off delivery**. To undo, click **Revoke sign-off** — the audit record remains.

**What to look at**: Every verification report carries an **artifact fingerprint** — the first 16 characters of the SHA-256 of the result text. Checking back months later, you can confirm that what you signed is exactly this artifact, not a replacement.

---

## About the demos

| Item | Detail |
| --- | --- |
| Runtime | Local `streamlit run streamlit_app.py`, 1180 px-wide Chromium viewport, Simplified Chinese UI |
| Data source | All built-in examples or locally generated fake data; no real business systems were connected |
| Animation spec | WebP animation, 3–8 frames, 5–13 seconds per loop, infinite loop, no audio, ≤300 KB each |
| Screenshot scope | Sidebar collapsed, top bar and floating buttons hidden, workspace only |
| Animation location | `docs/images/demo-*.webp` |
| Screenshot location | `assets/images/screenshots/*.png` |
| Orange dot | The orange ring in animations marks a click position; it isn't a UI element |
| Reproduction | Start the app with [README quick start](../README.en.md#quick-start) and follow the steps above |

> Want to add or update demo material? See "Demo asset spec" in the [contributing guide](../CONTRIBUTING.md). Note the written demo entries currently live in the [Chinese page](SCREENSHOTS.zh-CN.md).

> **No new animations were recorded for this round**: the defect-performance health score and trend shift sit below the summary table; `report-from-zip`, `--anonymize` and layered `settings` are CLI subcommands with no UI animation. See the [MANUAL](../MANUAL.md) and the [report viewer deep dive](tools/report-viewer.md) for steps.
