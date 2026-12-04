"""窄屏响应式布局回归：高列数降级、上传提示换行、底部悬浮留白。

这些断言守护 UI 审查中修复的三类视觉缺陷，避免样式被后续改动误删。
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONSTANTS = ROOT / "src" / "qa_toolkit" / "config" / "constants.py"
LOCALE_DETECTOR = ROOT / "src" / "qa_toolkit" / "core" / "locale_detector.py"


def test_high_column_blocks_degrade_on_narrow_screen():
    """窄屏断点：手机 <576px 单列堆叠，平板 576–991px ≥3 列布局两列换行（#579）。

    旧实现只有 900px 一条 30% 规则，375px 下 3 列仍挤一行（每列约 103px），
    是 issue #579 指出的根因；这里锁住新的分级断点，防止回退。
    """
    css = CONSTANTS.read_text(encoding="utf-8")
    assert "@media (max-width: 575px)" in css
    assert "@media (min-width: 576px) and (max-width: 991px)" in css
    # 手机：全部列单列堆叠
    mobile = css.split("@media (max-width: 575px)")[1].split("@media")[0]
    assert "flex: 1 1 100% !important" in mobile
    assert "min-width: 100% !important" in mobile
    # 平板：≥3 列布局每行约两列（保留 2 列布局的原生比例）
    tablet = css.split("@media (min-width: 576px) and (max-width: 991px)")[1].split("@media")[0]
    assert ':has(> div[data-testid="stColumn"]:nth-child(3))' in tablet
    assert "min-width: 48% !important" in tablet
    # 旧的 30% 压缩规则必须清除
    assert "min-width: 30% !important" not in css


def test_upload_hint_wraps_instead_of_truncating():
    """上传限制提示默认 nowrap，需覆盖为允许换行。"""
    css = CONSTANTS.read_text(encoding="utf-8")
    assert 'div[data-testid="stFileUploaderDropzoneInstructions"] span' in css
    assert "white-space: normal !important" in css


def test_bottom_padding_reserves_space_for_floating_button():
    """主内容底部留白需容纳右下角悬浮快捷操作按钮。"""
    css = CONSTANTS.read_text(encoding="utf-8")
    assert "padding-bottom: 6.5rem" in css


def test_locale_bootstrap_prefers_navigator_over_ip_fetch():
    """浏览器语言优先判定，避免中/英/韩用户触发跨域 IP 请求产生 CORS 报错。"""
    src = LOCALE_DETECTOR.read_text(encoding="utf-8")
    nav_call = src.index("const navLocale = fromNavigator()")
    fetch_pos = src.index("fetch(", nav_call)
    assert nav_call < fetch_pos, "navigator 判定必须早于 fetch"
    assert "if (navLocale)" in src
    # 仍保留 IP 兜底与浏览器语言兜底，不丢失能力
    assert "ipapi.co" in src
    assert "navigator.language" in src
