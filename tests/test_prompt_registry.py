"""Prompt 配置化回归测试：YAML 加载 / LRU 缓存 / 热更新 / 兜底 / 集成。"""
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from qa_toolkit.config import prompt_registry as pr
from qa_toolkit.tools.test_case_generator import TestCaseGenerator

NS = "test_case_generation"
REAL_YAML = pr._PROMPTS_DIR / f"{NS}.yaml"


@pytest.fixture(autouse=True)
def _clean_cache():
    pr.clear_cache()
    yield
    pr.clear_cache()


def _prompt(generator=None, **overrides):
    kw = dict(
        requirement="用户登录功能：输入正确账号密码可登录，错误则提示",
        id_prefix="TC", case_style="标准格式", language="中文",
    )
    kw.update(overrides)
    return (generator or TestCaseGenerator())._build_prompt(**kw)


# ---------------------------------------------------------------------------
# 1. 配置加载
# ---------------------------------------------------------------------------
def test_yaml_存在且结构完整():
    cfg = pr.get_config(NS)
    assert set(cfg) >= {"version", "style_instructions", "language_instructions",
                        "coverage_focus_options", "templates"}
    assert set(cfg["templates"]) == {"en", "zh"}
    assert "标准格式" in cfg["style_instructions"]
    assert "核心功能" in cfg["coverage_focus_options"]


def test_get_section_返回副本不污染缓存():
    a = pr.get_section(NS, "language_instructions")
    a["中文"] = "被外部篡改"
    b = pr.get_section(NS, "language_instructions")
    assert b["中文"] != "被外部篡改"


def test_非法命名空间被拒绝():
    for bad in ("../evil", "a/b", ".", ""):
        with pytest.raises(ValueError):
            pr._config_path(bad)


def test_界面覆盖维度选项与_yaml_同源():
    g = TestCaseGenerator()
    cfg_options = pr.get_section(NS, "coverage_focus_options")
    assert g.get_coverage_focus_options() == cfg_options


# ---------------------------------------------------------------------------
# 2. 热更新：改 YAML 后不重启、不清缓存即生效
# ---------------------------------------------------------------------------
def test_改配置后热更新生效(tmp_path):
    yaml_file = tmp_path / f"{NS}.yaml"
    shutil.copy(REAL_YAML, yaml_file)
    old = pr.set_prompts_dir(tmp_path)
    try:
        assert "资深软件测试专家" in _prompt()

        text = yaml_file.read_text(encoding="utf-8")
        assert "你是一位资深软件测试专家" in text
        yaml_file.write_text(
            text.replace("你是一位资深软件测试专家", "你是一位资深的测试架构大师"),
            encoding="utf-8",
        )
        # 推进 mtime，规避文件系统时间分辨率
        st = yaml_file.stat()
        os.utime(yaml_file, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))

        # 关键：不 clear_cache、不重启
        updated = _prompt()
        assert "测试架构大师" in updated
        assert "资深软件测试专家" not in updated
    finally:
        pr.set_prompts_dir(old)


def test_文件未变时命中缓存(tmp_path):
    yaml_file = tmp_path / f"{NS}.yaml"
    shutil.copy(REAL_YAML, yaml_file)
    old = pr.set_prompts_dir(tmp_path)
    try:
        first = _prompt()
        sig = pr._file_signature(yaml_file)
        assert pr._load_cached.cache_info().currsize >= 1
        for _ in range(50):
            assert _prompt() == first
        assert pr._file_signature(yaml_file) == sig
    finally:
        pr.set_prompts_dir(old)


# ---------------------------------------------------------------------------
# 3. 兜底：YAML 缺失 / 损坏时工具仍可用
# ---------------------------------------------------------------------------
def test_yaml_缺失时回退内置默认(tmp_path):
    old = pr.set_prompts_dir(tmp_path)  # 空目录，无 YAML
    try:
        prompt = _prompt()
        assert "资深软件测试专家" in prompt
        assert "TC001" in prompt
    finally:
        pr.set_prompts_dir(old)


def test_yaml_损坏时回退内置默认(tmp_path):
    (tmp_path / f"{NS}.yaml").write_text("这不是合法 YAML: [[[", encoding="utf-8")
    old = pr.set_prompts_dir(tmp_path)
    try:
        assert "资深软件测试专家" in _prompt()
    finally:
        pr.set_prompts_dir(old)


# ---------------------------------------------------------------------------
# 4. 与生成器集成：所有语言/风格/维度组合的 prompt 逐字节一致
# ---------------------------------------------------------------------------
def test_全组合_prompt_与基线一致():
    """快照录制方法：见测试下方注释。基线文件缺失时仅做自洽性断言。"""
    baseline = Path("/tmp/prompt_baseline.json")
    cases = []
    for lang in ("中文", "英文", "中英混合"):
        for style in ("标准格式", "详细步骤", "简洁格式", "BDD格式(Given-When-Then)"):
            for focus in (["核心功能"], ["核心功能", "边界值", "权限角色"]):
                for count in (12, 3, 10**9):
                    cases.append(dict(
                        requirement="用户登录功能：输入正确账号密码可登录，错误则提示",
                        id_prefix="TC", case_style=style, language=lang,
                        target_case_count=count, coverage_focus=focus,
                    ))
    g = TestCaseGenerator()
    prompts = [g._build_prompt(**c) for c in cases]
    assert len(prompts) == 72
    # 自洽性：超大用例数被 clamp 到 60，原始数字不出现在 prompt（每组第 3 个 case）
    assert "约60条" in prompts[2]
    assert "1000000000" not in prompts[2]

    if baseline.exists():
        old = json.loads(baseline.read_text(encoding="utf-8"))
        assert len(old) == len(prompts)
        diffs = [i for i in range(len(prompts)) if old[i] != prompts[i]]
        assert not diffs, f"prompt 与基线不一致的组合索引: {diffs[:10]}"


def test_未知风格_语言不崩溃():
    # 未预期的 case_style / language 走兜底，不抛 KeyError
    assert "TC001" in _prompt(case_style="不存在的风格")
    assert isinstance(_prompt(language="火星文"), str)


# 快照录制命令（改动前执行，供 test_全组合_prompt_与基线一致 使用）：
# PYTHONPATH=src .venv/bin/python - <<'PY'
# import json
# from qa_toolkit.tools.test_case_generator import TestCaseGenerator
# g = TestCaseGenerator(); out=[]
# for lang in ("中文","英文","中英混合"):
#   for style in ("标准格式","详细步骤","简洁格式","BDD格式(Given-When-Then)"):
#     for focus in (["核心功能"],["核心功能","边界值","权限角色"]):
#       for count in (12,3,10**9):
#         out.append(g._build_prompt("用户登录功能：输入正确账号密码可登录，错误则提示","TC",style,lang,target_case_count=count,coverage_focus=focus))
# json.dump(out, open("/tmp/prompt_baseline.json","w",encoding="utf-8"), ensure_ascii=False)
# PY
