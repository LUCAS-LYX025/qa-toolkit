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
from typing import List, Optional


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qa-toolkit",
        description="qa-toolkit 接口自动化命令行（生成测试并执行，输出 JUnit）",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="运行接口集合（JSON / YAML / 集合目录 ZIP）")
    run.add_argument("collection", help="集合文件路径（.json / .yaml / .yml / .zip）")
    run.add_argument("--base-url", default="", help="覆盖基础地址（默认取集合内 base_url）")
    run.add_argument("--env-config", default="", help="多环境配置 JSON 文件路径")
    run.add_argument("--env", default="", help="启用的环境名（需配合 --env-config）")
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
        "--notify-webhook",
        default="",
        help="执行完成通知地址（企微/钉钉/飞书机器人或自定义 webhook）",
    )
    run.add_argument(
        "--allow-private-targets",
        action="store_true",
        help="允许请求内网/回环地址（默认拒绝，谨慎使用）",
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
    elif args.env:
        print("❌ --env 需要配合 --env-config 使用", file=sys.stderr)
        return 2

    print(f"▶ 运行 {len(interfaces)} 个接口 | base_url={base_url} | mode={args.mode}")
    try:
        core.generate_test_cases(
            interfaces=interfaces,
            framework=args.mode,
            base_url=base_url,
            timeout=args.timeout,
            retry_times=args.retry,
            environment_config=env_config,
            notify_webhook=args.notify_webhook,
        )
        results = core.run_tests(args.mode)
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
    if args.command == "secret-key":
        return cmd_secret_key(args)
    if args.command == "encrypt":
        return cmd_encrypt(args)
    parser.error(f"未知命令: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
