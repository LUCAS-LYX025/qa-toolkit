"""qa-toolkit 命令行入口（对标 Bruno CLI 的 ``bru run``）。

用法示例::

    python -m qa_toolkit.cli run collection.json
    python -m qa_toolkit.cli run collection.yaml --base-url https://dev.example.com --junit out.xml
    python -m qa_toolkit.cli run collection.zip --env-config env.json --env dev

设计取舍（见 DESIGN.md）：
- CLI 只是生成/执行通道的薄包装，不引入第二套执行内核；
- 输出 JUnit XML 直接复用注册式导出器，CI 一条命令接入；
- 退出码：全部通过 0，存在失败/错误 1，参数或环境问题 2。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def _build_parser() -> argparse.ArgumentParser:
    from qa_toolkit import __version__

    parser = argparse.ArgumentParser(
        prog="qa-toolkit",
        description="qa-toolkit 接口自动化命令行（生成测试并执行，输出 JUnit）",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"qa-toolkit {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="运行接口集合（JSON / YAML / 集合目录 ZIP）")
    run.add_argument("collection", help="集合文件路径（.json / .yaml / .yml / .zip）")
    run.add_argument("--base-url", default="", help="覆盖基础地址（默认取集合内 base_url）")
    run.add_argument("--env-config", default="", help="多环境配置 JSON 文件路径")
    run.add_argument("--env", default="", help="启用的环境名（需配合 --env-config）")
    run.add_argument(
        "--envs", default="",
        help="环境矩阵：逗号分隔的多个环境名，逐环境执行并按环境汇总（需配合 --env-config）",
    )
    run.add_argument(
        "--mode",
        default="requests_script",
        choices=["requests_script", "pytest", "unittest"],
        help="执行模式（默认 requests_script，零第三方依赖）",
    )
    run.add_argument("--timeout", type=int, default=10, help="单请求超时秒数（默认 10）")
    run.add_argument("--retry", type=int, default=0, help="失败重试次数（默认 0）")
    run.add_argument("--junit", default="", help="JUnit XML 输出路径（CI 消费）")
    run.add_argument("--json-out", default="", help="完整结果 JSON 输出路径（可选）")
    run.add_argument(
        "-g", "--grep", default="",
        help="按用例名/路径/标签筛选（支持 @tag 与正则，对标 Playwright --grep）",
    )
    run.add_argument(
        "-G", "--grep-invert", default="",
        help="排除匹配用例名/路径/标签的结果（对标 Playwright --grep-invert）",
    )
    run.add_argument(
        "--notify-webhook",
        default="",
        help="执行完成通知地址（企微/钉钉/飞书机器人或自定义 webhook）",
    )
    run.add_argument(
        "--allow-private-targets",
        action="store_true",
        help="允许请求内网/回环地址（默认拒绝，谨慎使用）",
    )
    run.add_argument(
        "--noise-field", action="append", default=[],
        help="响应比对时忽略的动态字段路径，如 data.createdAt（可重复或逗号分隔）",
    )
    replay = sub.add_parser(
        "replay", help="HAR 回放：按录制顺序重放请求，用录制响应做快照基线",
    )
    replay.add_argument("har", help="HAR 文件路径（浏览器导出的 .har）")
    replay.add_argument("--base-url", default="", help="覆盖录制里的 base_url")
    replay.add_argument("--env-config", default="", help="多环境配置 JSON 文件路径")
    replay.add_argument("--env", default="", help="启用的环境名（需配合 --env-config）")
    replay.add_argument("--junit", default="", help="JUnit XML 输出路径")
    replay.add_argument("--json-out", default="", help="完整结果 JSON 输出路径")
    replay.add_argument(
        "--strict-body", action="store_true",
        help="严格比对整个响应体（默认只比对录制响应里出现的字段）",
    )
    replay.add_argument(
        "--noise-field", action="append", default=[],
        help="回放时忽略的动态字段路径，如 data.createdAt（可重复或逗号分隔）",
    )
    bundle = sub.add_parser(
        "bundle-report", help="把 HTML 报告 + 附件 + JUnit 打成自包含 zip（便于 CI 归档分享）",
    )
    bundle.add_argument("results_json", help="run --json-out 产出的结果 JSON 路径")
    bundle.add_argument("--output", default="", help="zip 输出路径（默认与结果 JSON 同目录）")
    bundle.add_argument("--attachments", default="", help="附件目录（默认从结果 JSON 推断）")
    bundle.add_argument(
        "--trace-policy", choices=["all", "failed", "none"], default="all",
        help="附件保留策略：all=全部（默认），failed=仅失败/错误/重试/flaky 用例，none=不打包附件",
    )
    bundle.add_argument(
        "--anonymize", action="store_true",
        help="匿名化交付：用例名/ID 替换为稳定 case_NNN（默认关闭，mapping 不进 zip）",
    )
    bundle.add_argument(
        "--mapping-file", default="",
        help="匿名化映射文件路径（跨导出复用同一别名；默认写 zip 旁 .mapping.json）",
    )
    viewer = sub.add_parser(
        "report-viewer",
        help="生成单文件交互式报告查看器（TypeScript 前端，数据与 trace 内联，离线可用）",
    )
    viewer.add_argument("results_json", help="run --json-out 产出的结果 JSON 路径")
    viewer.add_argument("--output", default="", help="HTML 输出路径（默认与结果 JSON 同目录）")
    viewer.add_argument("--attachments", default="", help="trace 附件目录（可选，内联进 HTML）")
    from_zip = sub.add_parser(
        "report-from-zip",
        help="从 bundle-report 归档 zip 反向渲染单文件 HTML（离线回灌，无需原始结果目录）",
    )
    from_zip.add_argument("bundle", help="bundle-report 产出的 .zip 路径")
    from_zip.add_argument("--output", default="", help="HTML 输出路径（默认与 zip 同目录）")
    settings = sub.add_parser(
        "settings", help="查看内置默认 + 用户覆盖后的配置（对标 MantisBT 分层配置）",
    )
    settings.add_argument("--user", default="", help="用户覆盖层 JSON 路径（默认 workspace/settings.json）")
    settings.add_argument(
        "--action", choices=["show", "init", "backup"], default="show",
        help="show=查看合并配置（默认），init=生成用户层模板，backup=备份已有用户层",
    )
    sub.add_parser("secret-key", help="生成敏感变量加密密钥（Fernet，写入 QA_TOOLKIT_SECRET_KEY）")
    encrypt = sub.add_parser("encrypt", help="加密敏感变量值，输出 enc: 前缀密文")
    encrypt.add_argument("value", nargs="?", default=None, help="明文（省略时从 stdin 读取）")
    encrypt.add_argument("--key", default="", help="Fernet 密钥（默认取环境变量 QA_TOOLKIT_SECRET_KEY）")
    return parser


def _load_env_config(path: str, env_name: str):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("环境配置必须是 JSON 对象")
    if env_name:
        raw["active_env"] = env_name
    return raw


def _run_single(interfaces, base_url, env_config, args) -> dict:
    """单环境执行：生成 + 跑测试，返回结果字典。"""
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore

    core = InterfaceAutoTestCore()
    core.set_allow_private_targets(bool(args.allow_private_targets))
    core.generate_test_cases(
        interfaces=interfaces,
        framework=args.mode,
        base_url=base_url,
        timeout=args.timeout,
        retry_times=args.retry,
        environment_config=env_config,
        notify_webhook=args.notify_webhook,
        noise_fields=getattr(args, "noise_field", []),
    )
    return core.run_tests(args.mode)


def cmd_run(args: argparse.Namespace) -> int:
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore
    from qa_toolkit.core import api_automation_registry as auto_reg

    collection_path = Path(args.collection)
    if not collection_path.exists():
        print(f"❌ 集合文件不存在: {collection_path}", file=sys.stderr)
        return 2

    core = InterfaceAutoTestCore()
    core.set_allow_private_targets(bool(args.allow_private_targets))
    try:
        interfaces = core.parse_document(str(collection_path))
    except Exception as exc:
        print(f"❌ 集合解析失败: {exc}", file=sys.stderr)
        return 2
    if not interfaces:
        print("❌ 集合里没有可用接口", file=sys.stderr)
        return 2

    # 按标签/名称筛选（对标 Playwright --grep / --grep-invert）
    if args.grep or args.grep_invert:
        interfaces, grep_warnings = auto_reg.filter_cases_by_grep(
            interfaces, args.grep, args.grep_invert
        )
        for warning in grep_warnings:
            print(f"⚠️ {warning}", file=sys.stderr)
        if not interfaces:
            print("❌ grep 筛选后没有匹配用例", file=sys.stderr)
            return 2
        print(f"🔎 grep 筛选后 {len(interfaces)} 个接口")

    base_url = str(args.base_url or "").strip() or str(
        (core.last_parse_meta or {}).get("detected_base_url") or ""
    )
    if not base_url:
        print("❌ 未指定 base_url（--base-url 或集合内 base_url 至少一个）", file=sys.stderr)
        return 2

    env_config = None
    if args.env_config:
        try:
            env_config = _load_env_config(args.env_config, args.env)
        except Exception as exc:
            print(f"❌ 环境配置无效: {exc}", file=sys.stderr)
            return 2
    elif args.env or args.envs:
        print("❌ --env/--envs 需要配合 --env-config 使用", file=sys.stderr)
        return 2

    matrix_envs = [x.strip() for x in str(args.envs or "").split(",") if x.strip()]
    if matrix_envs and env_config:
        available = env_config.get("environments") or {}
        unknown = [name for name in matrix_envs if name not in available]
        if unknown:
            print(f"❌ 环境矩阵含未定义的环境: {', '.join(unknown)}", file=sys.stderr)
            return 2

    print(f"▶ 运行 {len(interfaces)} 个接口 | base_url={base_url} | mode={args.mode}")
    try:
        if matrix_envs:
            # 环境矩阵：同一集合逐环境执行，结果按环境汇总（对标 Playwright projects 矩阵）。
            matrix_results = []
            for env_name in matrix_envs:
                print(f"  ── 环境 {env_name} ──")
                per_env = _load_env_config(args.env_config, env_name)
                result = _run_single(interfaces, base_url, per_env, args)
                result["environment"] = env_name
                matrix_results.append(result)
                p = int(result.get("passed") or 0)
                t = int(result.get("total") or 0)
                print(f"     {env_name}: {p}/{t} passed")
            results = auto_reg.merge_environment_results(matrix_results)
            print(f"📊 环境矩阵汇总 {len(matrix_results)} 个环境")
        else:
            results = _run_single(interfaces, base_url, env_config, args)
    except Exception as exc:
        print(f"❌ 执行失败: {exc}", file=sys.stderr)
        return 2

    total = int(results.get("total") or 0)
    passed = int(results.get("passed") or 0)
    failed = int(results.get("failed") or 0)
    errors = int(results.get("errors") or 0)
    print(f"✅ 完成 total={total}, passed={passed}, failed={failed}, errors={errors}")

    if args.junit:
        items = auto_reg.get_export_items({"test_results": results})
        junit_item = next((i for i in items if i.get("file_name", "").endswith(".junit.xml")), None)
        data = junit_item.get("data") if junit_item else None
        if data:
            payload = data.encode("utf-8") if isinstance(data, str) else bytes(data)
            Path(args.junit).write_bytes(payload)
            print(f"📄 JUnit 报告: {args.junit}")
        else:
            print("⚠️ 未能生成 JUnit 报告", file=sys.stderr)

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        print(f"📄 结果 JSON: {args.json_out}")

    return 0 if failed == 0 and errors == 0 and total > 0 else 1


def cmd_replay(args: argparse.Namespace) -> int:
    """HAR 回放：按录制顺序重放请求，录制响应作为断言基线。"""
    from qa_toolkit.core.api_test_core import InterfaceAutoTestCore
    from qa_toolkit.core import api_automation_registry as auto_reg

    har_path = Path(args.har)
    if not har_path.exists():
        print(f"❌ HAR 文件不存在: {har_path}", file=sys.stderr)
        return 2

    core = InterfaceAutoTestCore()
    try:
        interfaces = core.parse_document(str(har_path))
    except Exception as exc:
        print(f"❌ HAR 解析失败: {exc}", file=sys.stderr)
        return 2
    if not interfaces:
        print("❌ HAR 里没有可回放的请求", file=sys.stderr)
        return 2

    base_url = str(args.base_url or "").strip() or str(
        (core.last_parse_meta or {}).get("detected_base_url") or ""
    )
    if not base_url:
        print("❌ 未指定 base_url（--base-url 或 HAR 内 URL 至少一个）", file=sys.stderr)
        return 2

    env_config = None
    if args.env_config:
        try:
            env_config = _load_env_config(args.env_config, args.env)
        except Exception as exc:
            print(f"❌ 环境配置无效: {exc}", file=sys.stderr)
            return 2

    # 顺序保证：HAR 的 entries 顺序即回放顺序，不重排、不并行。
    print(f"▶ HAR 回放 {len(interfaces)} 条请求（按录制顺序）| base_url={base_url}")
    try:
        core.generate_test_cases(
            interfaces=interfaces,
            framework="requests_script",
            base_url=base_url,
            timeout=10,
            retry_times=0,
            template_style="严格模板" if args.strict_body else "标准模板",
            environment_config=env_config,
            noise_fields=getattr(args, "noise_field", []),
        )
        results = core.run_tests("requests_script")
    except Exception as exc:
        print(f"❌ 回放失败: {exc}", file=sys.stderr)
        return 2

    total = int(results.get("total") or 0)
    passed = int(results.get("passed") or 0)
    failed = int(results.get("failed") or 0)
    errors = int(results.get("errors") or 0)
    print(f"✅ 回放完成 total={total}, passed={passed}, failed={failed}, errors={errors}")

    if args.junit:
        items = auto_reg.get_export_items({"test_results": results})
        junit_item = next((i for i in items if i.get("file_name", "").endswith(".junit.xml")), None)
        data = junit_item.get("data") if junit_item else None
        if data:
            payload = data.encode("utf-8") if isinstance(data, str) else bytes(data)
            Path(args.junit).write_bytes(payload)
            print(f"📄 JUnit 报告: {args.junit}")
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
    return 0 if failed == 0 and errors == 0 and total > 0 else 1


def cmd_report_viewer(args: argparse.Namespace) -> int:
    """把结果 JSON 装配成单文件交互式 HTML（渲染逻辑在 TypeScript 前端）。"""
    from qa_toolkit.reporting import report_viewer

    results_path = Path(args.results_json)
    if not results_path.exists():
        print(f"❌ 结果 JSON 不存在: {results_path}", file=sys.stderr)
        return 2
    try:
        results = json.loads(results_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"❌ 结果 JSON 无效: {exc}", file=sys.stderr)
        return 2

    output = Path(args.output) if args.output else results_path.with_name("report_viewer.html")
    attach_dir = args.attachments or None
    written = report_viewer.write_viewer_html(output, results, attachment_dir=attach_dir)
    if not written:
        print("❌ 查看器模板缺失，无法生成（请检查 reporting/viewer/report_viewer.html）", file=sys.stderr)
        return 2
    print(f"🖥 交互式报告查看器: {written} ({Path(written).stat().st_size} bytes，离线可用)")
    return 0


def cmd_report_from_zip(args: argparse.Namespace) -> int:
    """从归档 zip 反向渲染查看器（离线回灌，不需要当初的结果目录）。"""
    from qa_toolkit.reporting import report_viewer

    bundle = Path(args.bundle)
    if not bundle.is_file():
        print(f"❌ 报告 zip 不存在: {bundle}", file=sys.stderr)
        return 2
    results, traces = report_viewer.load_bundle_payload(bundle)
    if not results:
        print("❌ zip 里没有可用的 results.json，无法渲染", file=sys.stderr)
        return 2
    output = Path(args.output) if args.output else bundle.with_name(bundle.stem + "_viewer.html")
    written = report_viewer.write_viewer_html(output, results, traces=traces)
    if not written:
        print("❌ 查看器模板缺失，无法生成（请检查 reporting/viewer/report_viewer.html）", file=sys.stderr)
        return 2
    print(f"🖥 从归档还原查看器: {written}（内联 {len(traces)} 份 trace，离线可用）")
    return 0


def cmd_settings(args: argparse.Namespace) -> int:
    """查看/初始化/备份分层配置（内置默认 + 用户覆盖）。"""
    from qa_toolkit.config import settings as app_settings

    path = app_settings.user_settings_path(args.user or None)
    action = str(getattr(args, "action", "show") or "show")
    if action == "init":
        target = app_settings.init_user_settings(path)
        print(f"📝 已生成用户配置模板: {target}（升级不会被内置默认覆盖）")
        return 0
    if action == "backup":
        backup = app_settings.backup_user_settings(path)
        if not backup:
            print(f"ℹ️ 没有可备份的用户配置: {path}", file=sys.stderr)
            return 0
        print(f"📦 已备份用户配置: {backup}")
        return 0
    merged, warnings = app_settings.load_settings(path)
    for warning in warnings:
        print(f"⚠️ {warning}", file=sys.stderr)
    print(json.dumps(merged, ensure_ascii=False, indent=2))
    return 0


def cmd_bundle_report(args: argparse.Namespace) -> int:
    """报告产物化：自包含 zip（HTML + 附件 + JUnit + 结果 JSON）。

    --trace-policy 只影响附件条目：all 全保留（默认），failed 仅保留失败/错误
    （及重试/flaky）用例的附件，none 不打包附件；HTML/JUnit/JSON 等照常打包。
    --anonymize 打开时用例名/ID 换成稳定别名，mapping 写到 zip 外（不进产物）。
    """
    import io
    import re
    import zipfile

    from qa_toolkit.core import api_automation_registry as auto_reg
    from qa_toolkit.core import report_anonymizer as anon
    from qa_toolkit.paths import REPORTS_DIR

    policy = str(getattr(args, "trace_policy", "all") or "all").lower()
    if policy not in ("all", "failed", "none"):
        policy = "all"
    anonymize = bool(getattr(args, "anonymize", False))

    results_path = Path(args.results_json)
    if not results_path.exists():
        print(f"❌ 结果 JSON 不存在: {results_path}", file=sys.stderr)
        return 2
    try:
        results = json.loads(results_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"❌ 结果 JSON 无效: {exc}", file=sys.stderr)
        return 2

    output = Path(args.output) if args.output else results_path.with_suffix(".report.zip")
    mapping_file = str(getattr(args, "mapping_file", "") or (str(output) + ".mapping.json"))
    anon_mapping: Dict[str, Any] = {}
    if anonymize:
        prior = anon.load_mapping(mapping_file)
        results, _, anon_mapping = anon.anonymize_payloads(results, [], prior)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("results.json", json.dumps(results, ensure_ascii=False, indent=2, default=str))
        items = auto_reg.get_export_items({"test_results": results})
        for item in items:
            data = item.get("data")
            if data is None:
                continue
            payload = data.encode("utf-8") if isinstance(data, str) else bytes(data)
            archive.writestr(item.get("file_name") or "export.bin", payload)

        # 附件目录：显式指定 > 结果 JSON 里记录的路径 > workspace/reports/attachments
        attach_dir = Path(args.attachments) if args.attachments else None
        if attach_dir is None:
            candidates = [
                str(d.get("attachment_path") or "") for d in (results.get("test_details") or [])
                if isinstance(d, dict)
            ] + [str(d.get("trace_path") or "") for d in (results.get("test_details") or []) if isinstance(d, dict)]
            for candidate in candidates:
                if candidate and Path(candidate).parent.exists():
                    attach_dir = Path(candidate).parent
                    break
        if attach_dir is None:
            attach_dir = REPORTS_DIR / "attachments"

        # 关联附件与用例：优先用 detail 的 trace_path/attachment_path 文件名，
        # 其次按写附件时的命名规则 {safe_case_id}_{trace|attachment}.json 匹配。
        details = [d for d in (results.get("test_details") or []) if isinstance(d, dict)]

        def _safe_case_id(value) -> str:
            # 与 api_test_core.write_trace_attachment/write_attachment 的命名规则一致。
            return re.sub(r"[^A-Za-z0-9_-]", "_", str(value or ""))[:80]

        def _needs_diagnostics(detail: dict) -> bool:
            if str(detail.get("status") or "").lower() in ("failed", "error"):
                return True
            if detail.get("flaky") or detail.get("is_flaky"):
                return True
            if str(detail.get("mark") or "").lower() == "flaky":
                return True
            for key in ("retry", "retries", "retry_count", "poll_attempts", "attempts"):
                try:
                    if int(detail.get(key) or 0) > 0:
                        return True
                except (TypeError, ValueError):
                    continue
            return False

        all_case_ids, diagnostic_case_ids = set(), set()
        all_names, diagnostic_names = set(), set()
        for detail in details:
            diagnostic = _needs_diagnostics(detail)
            case_id = _safe_case_id(detail.get("case_id") or detail.get("test_name") or "")
            if case_id:
                all_case_ids.add(case_id)
                if diagnostic:
                    diagnostic_case_ids.add(case_id)
            for key in ("trace_path", "attachment_path"):
                name = Path(str(detail.get(key) or "")).name
                if not name:
                    continue
                all_names.add(name)
                if diagnostic:
                    diagnostic_names.add(name)

        kept = skipped = 0
        # 匿名化交付时不落盘原始附件：附件 JSON 里仍含真实用例名，会绕过脱敏。
        if attach_dir.is_dir() and not anonymize:
            for file_path in sorted(attach_dir.rglob("*")):
                if not file_path.is_file():
                    continue
                if policy == "none":
                    skipped += 1
                    continue
                if policy == "failed":
                    name = file_path.name
                    if name in diagnostic_names:
                        keep = True
                    elif name in all_names:
                        keep = False
                    else:
                        match = re.match(r"^(.+?)_(trace|attachment)\.json$", name)
                        if match:
                            case_id = match.group(1)
                            if case_id in diagnostic_case_ids:
                                keep = True
                            elif case_id in all_case_ids:
                                keep = False
                            else:
                                keep = True  # 无法关联 → 保守保留，避免丢诊断材料
                        else:
                            keep = True  # 非标准命名 → 无法关联 → 保守保留
                    if not keep:
                        skipped += 1
                        continue
                archive.write(file_path, "attachments/" + str(file_path.relative_to(attach_dir)))
                kept += 1
        # 交互式查看器：单文件 HTML，结果与 trace 全部内联，双击即开、无需服务端。
        # 顺带补上「zip 里没有 HTML 报告」的实现偏差：旧 html exporter 依赖 html_bytes，
        # 这里只传 test_results 时会被跳过（见 DESIGN 第 31 节）。
        from qa_toolkit.reporting import report_viewer as _viewer
        traces = _viewer.load_trace_files(attach_dir)
        if policy == "none":
            traces = []
        elif policy == "failed":
            traces = [
                t for t in traces
                if not t.get("case_id")
                or _safe_case_id(t.get("case_id")) in diagnostic_case_ids
            ]
        if anonymize:
            # 第一次匿名化只处理了 results；这里用同一 mapping 处理 trace 并落盘映射。
            results, traces, anon_mapping = anon.anonymize_payloads(results, traces, anon_mapping)
            anon.write_mapping(mapping_file, anon_mapping)
            print(f"🔒 匿名化交付：{len(anon_mapping['names'])} 个别名，mapping 写在 zip 外 {mapping_file}")
        viewer_html = _viewer.render_viewer_html(results, traces=traces)
        if viewer_html:
            archive.writestr("report_viewer.html", viewer_html)
            print(f"🖥 交互式查看器: report_viewer.html（内联 {len(traces)} 份 trace）")
        print(f"📎 附件保留策略: {policy}（保留 {kept} 个，跳过 {skipped} 个）")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(buffer.getvalue())
    print(f"📦 自包含报告: {output} ({output.stat().st_size} bytes)")
    return 0


def cmd_secret_key(args: argparse.Namespace) -> int:
    from cryptography.fernet import Fernet

    print(Fernet.generate_key().decode())
    print("将上面的值写入环境变量 QA_TOOLKIT_SECRET_KEY，然后用 encrypt 子命令加密变量。", file=sys.stderr)
    return 0


def cmd_encrypt(args: argparse.Namespace) -> int:
    from cryptography.fernet import Fernet

    key = str(args.key or "").strip() or os.environ.get("QA_TOOLKIT_SECRET_KEY", "")
    if not key:
        print("❌ 请提供 --key 或设置 QA_TOOLKIT_SECRET_KEY", file=sys.stderr)
        return 2
    value = args.value if args.value is not None else sys.stdin.read().strip()
    try:
        encrypted = Fernet(key.encode()).encrypt(value.encode("utf-8")).decode("utf-8")
    except Exception as exc:
        print(f"❌ 加密失败: {exc}", file=sys.stderr)
        return 2
    print("enc:" + encrypted)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "replay":
        return cmd_replay(args)
    if args.command == "bundle-report":
        return cmd_bundle_report(args)
    if args.command == "report-viewer":
        return cmd_report_viewer(args)
    if args.command == "report-from-zip":
        return cmd_report_from_zip(args)
    if args.command == "settings":
        return cmd_settings(args)
    if args.command == "secret-key":
        return cmd_secret_key(args)
    if args.command == "encrypt":
        return cmd_encrypt(args)
    parser.error(f"未知命令: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
