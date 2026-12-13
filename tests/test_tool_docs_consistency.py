"""工具内嵌说明（使用说明 / 注意事项）的一致性回归锁。

get_tool_doc() 会用译文整体替换源文，所以新增能力必须同时写进
support/documentation.py 的源文和四种语言的 tool_docs 词条。
只改一边，切语言后用户看到的就是旧说明。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
LOCALES = ("zh-CN", "en-US", "zh-TW", "ko-KR")
LOCALE_DIR = ROOT / "src" / "qa_toolkit" / "config" / "locales"


def _source_docs() -> dict:
    from qa_toolkit.support.documentation import ToolDocumentationManager

    return ToolDocumentationManager().tool_docs


def _locale_docs(locale: str) -> dict:
    path = LOCALE_DIR / f"{locale}.json"
    return json.loads(path.read_text(encoding="utf-8"))["tool_docs"]


def _text(doc: dict) -> str:
    return doc["usage"] + doc["notes"]


class TestToolDocsStructure:
    def test_source_and_all_locales_share_tool_keys(self):
        expected = set(_source_docs())
        for locale in LOCALES:
            actual = set(_locale_docs(locale))
            assert actual == expected, (
                f"{locale} 工具说明词条与源文不一致：缺 {expected - actual}，多 {actual - expected}"
            )


class TestDataGeneratorDocs:
    SOURCE_NEEDLES = (
        "造数据修饰符",
        "质量体检",
        "JSONL",
        "Alpaca",
        "ShareGPT",
        "正则规则上限 128 字符",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("修饰符", "质量体检", "Alpaca", "ShareGPT", "128 字符"),
        "en-US": ("Modifiers", "Quality check", "Alpaca", "ShareGPT", "128"),
        "zh-TW": ("修飾詞", "品質健檢", "Alpaca", "ShareGPT", "128"),
        "ko-KR": ("수식어", "품질 검사", "Alpaca", "ShareGPT", "128"),
    }
    FAKER_INSTALLED = {
        "zh-CN": "已随 requirements.txt",
        "en-US": "ships with requirements.txt",
        "zh-TW": "已隨 requirements.txt",
        "ko-KR": "requirements.txt에 포함",
    }

    def test_source_mentions_new_capabilities(self):
        text = _text(_source_docs()["data_generator"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文数据生成说明缺「{needle}」"

    def test_every_locale_mentions_new_capabilities(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["data_generator"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle in text, f"{locale} 数据生成说明缺「{needle}」"

    def test_faker_is_no_longer_described_as_extra_install(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["data_generator"])
            assert self.FAKER_INSTALLED[locale] in text, (
                f"{locale} 仍把 Faker 写成需要单独安装"
            )


class TestInterfaceAutomationDocs:
    SOURCE_NEEDLES = ("HAR", "BRU", "Curl", "JUnit XML", "认证态自愈", "受限 DSL", "噪声字段")
    LOCALE_NEEDLES = {
        "zh-CN": ("HAR", "BRU", "Curl", "JUnit XML", "认证态自愈", "受限 DSL", "噪声字段"),
        "en-US": ("HAR", "BRU", "Curl", "JUnit XML", "auth self-healing", "restricted DSL", "noise fields"),
        "zh-TW": ("HAR", "BRU", "Curl", "JUnit XML", "認證態自癒", "受限 DSL", "噪聲欄位"),
        "ko-KR": ("HAR", "BRU", "Curl", "JUnit XML", "인증 자동 복구", "제한적 DSL", "노이즈 필드"),
    }

    def test_source_reflects_current_capabilities(self):
        text = _text(_source_docs()["interface_auto_test"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文接口自动化说明缺「{needle}」"

    def test_every_locale_reflects_current_capabilities(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["interface_auto_test"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle in text, f"{locale} 接口自动化说明缺「{needle}」"


class TestCaseGeneratorDocs:
    SOURCE_NEEDLES = ("模板参数", "质量体检", "尝试记录")
    LOCALE_NEEDLES = {
        "zh-CN": ("模板参数", "质量体检", "尝试记录"),
        "en-US": ("Template parameters", "Quality check", "attempts"),
        "zh-TW": ("模板參數", "品質健檢", "嘗試記錄"),
        "ko-KR": ("템플릿 매개변수", "품질 검사", "시도"),
    }

    def test_source_mentions_template_params_and_quality_check(self):
        text = _text(_source_docs()["test_case_generator"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文用例生成说明缺「{needle}」"

    def test_every_locale_mentions_template_params_and_quality_check(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["test_case_generator"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle in text, f"{locale} 用例生成说明缺「{needle}」"


class TestTrackingPerformanceDocs:
    SOURCE_NEEDLES = ("质量健康分", "Elite", "趋势偏移", "不建议当作个人绩效唯一依据")
    LOCALE_NEEDLES = {
        "zh-CN": ("质量健康分", "Elite", "趋势偏移", "个人绩效唯一依据"),
        "en-US": ("health score", "Elite", "prior snapshot", "sole individual performance"),
        "zh-TW": ("品質健康分", "Elite", "趨勢偏移", "個人績效唯一依據"),
        "ko-KR": ("건강 점수", "Elite", "이전 스냅샷", "개인 성과의 유일한 근거"),
    }

    def test_source_mentions_health_score(self):
        text = _text(_source_docs()["tracking_performance"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文缺陷绩效说明缺「{needle}」"

    def test_every_locale_mentions_health_score(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["tracking_performance"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle in text, f"{locale} 缺陷绩效说明缺「{needle}」"


class TestImageProcessorDocs:
    def test_source_and_all_locales_mention_numeric_adjust_default(self):
        """issue #598：交互裁剪默认关闭，源文与四语都必须写清数值微调是默认方式。"""
        needles = {
            "source": "数值微调",
            "zh-CN": "数值微调",
            "en-US": "Numeric adjust",
            "zh-TW": "數值微調",
            "ko-KR": "수치 조정",
        }
        for label, doc in [("source", _source_docs()["image_processor"])] + [
            (loc, _locale_docs(loc)["image_processor"]) for loc in LOCALES
        ]:
            text = _text(doc)
            assert needles[label].lower() in text.lower(), (
                f"{label} 图片工具说明缺「{needles[label]}」（issue #598 默认数值微调）"
            )


class TestRegexDocs:
    def test_no_stale_three_module_claim(self):
        assert "三大功能模块" not in _text(_source_docs()["regex_tester"])
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["regex_tester"])
            assert "三大" not in text, f"{locale} 正则工具仍写「三大模块」，实际有四个"


class TestLogAnalyzerDocs:
    """平台对标增强后，源文与四语必须同步说明新能力，并去掉已失效的旧描述。"""

    SOURCE_NEEDLES = (
        "格式识别", "标签分面", "级别分布直方图", "条件预设", "阈值告警", ".gz", ".zip",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("格式识别", "标签分面", "级别分布直方图", "条件预设", "阈值告警", ".gz", ".zip"),
        "en-US": ("format detection", "label facets", "level histogram", "saved presets", "alert thresholds", ".gz", ".zip"),
        "zh-TW": ("格式識別", "標籤分面", "級別分佈直方圖", "條件預設", "閾值告警", ".gz", ".zip"),
        "ko-KR": ("형식 감지", "라벨 패싯", "레벨 히스토그램", "조건 프리셋", "알림 임계값", ".gz", ".zip"),
    }

    def test_source_mentions_new_capabilities(self):
        text = _text(_source_docs()["log_analyzer"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文日志分析说明缺「{needle}」"

    def test_every_locale_mentions_new_capabilities(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["log_analyzer"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} 日志分析说明缺「{needle}」"

    def test_no_stale_auto_apply_claim(self):
        stale = ("自动应用过滤", "自動應用過濾", "optional auto-apply", "streaming/limited")
        docs = [("source", _source_docs()["log_analyzer"])]
        docs += [(loc, _locale_docs(loc)["log_analyzer"]) for loc in LOCALES]
        for label, doc in docs:
            text = _text(doc)
            for needle in stale:
                assert needle not in text, f"{label} 仍写有已失效的描述「{needle}」"


class TestTimeSemanticsDocs:
    """dayjs / Joda-Time / date-fns 对标后，源文与四语必须同步语义时间能力。"""

    SOURCE_NEEDLES = ("语义时间", "相对时间", "精确秒数", "严格", "左闭右开", "100 天", "ISO 周历", "季度")
    LOCALE_NEEDLES = {
        "zh-CN": ("语义时间", "相对时间", "精确秒数", "严格", "左闭右开", "100 天", "ISO 周历", "季度"),
        "en-US": ("semantic time", "relative time", "exact seconds", "strict", "left-closed", "100 items", "ISO week", "quarter"),
        "zh-TW": ("語意時間", "相對時間", "精確秒數", "嚴格", "左閉右開", "100 天", "ISO 週曆", "季度"),
        "ko-KR": ("의미 시간", "상대 시간", "정확한 초", "엄격", "왼쪽 포함", "100개", "ISO 주", "분기"),
    }

    def test_source_mentions_semantic_time(self):
        text = _text(_source_docs()["time_processor"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文时间说明缺「{needle}」"

    def test_every_locale_mentions_semantic_time(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["time_processor"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} 时间说明缺「{needle}」"


class TestDependencyHints:
    def test_croniter_is_not_described_as_missing_dependency(self):
        """croniter 已在 requirements-ui.txt，说明里不该再叫用户单独装。"""
        stale = (
            "需要安装croniter",
            "需要安裝croniter",
            "depends on the `croniter`",
            "라이브러리에 의존합니다",
        )
        docs = [("source", _source_docs()["time_processor"])]
        docs += [(loc, _locale_docs(loc)["time_processor"]) for loc in LOCALES]
        for label, doc in docs:
            text = _text(doc)
            for needle in stale:
                assert needle not in text, f"{label} 仍把 croniter 写成需要单独安装"


class TestBiAnalyzerDocs:
    """平台对标增强后，源文与四语必须同步说明新能力，并去掉已失效的标签数描述。"""

    SOURCE_NEEDLES = ("全局过滤", "计算指标", "图表预设", "字段 X-Ray", "指标告警", "AST")
    LOCALE_NEEDLES = {
        "zh-CN": ("全局过滤", "计算指标", "图表预设", "字段 X-Ray", "指标告警", "AST"),
        "en-US": ("global filters", "calculated metrics", "chart presets", "field X-Ray", "metric alerts", "AST"),
        "zh-TW": ("全域過濾", "計算指標", "圖表預設", "欄位 X-Ray", "指標告警", "AST"),
        "ko-KR": ("전역 필터", "계산 지표", "차트 프리셋", "필드 X-Ray", "지표 알림", "AST"),
    }

    def test_source_mentions_new_capabilities(self):
        text = _text(_source_docs()["bi_analyzer"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文 BI 说明缺「{needle}」"

    def test_every_locale_mentions_new_capabilities(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["bi_analyzer"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} BI 说明缺「{needle}」"


class TestBiDocsNoStaleTabCount:
    """BI 实际有 7 个主标签，文档不再写「六个分析标签」。"""

    def test_no_stale_six_tabs_claim(self):
        stale = ("六个分析标签", "six analysis tabs")
        for path in (
            ROOT / "MANUAL.md",
            ROOT / "docs" / "SCREENSHOTS.md",
            ROOT / "docs" / "SCREENSHOTS.zh-CN.md",
        ):
            text = path.read_text(encoding="utf-8")
            for needle in stale:
                assert needle not in text, f"{path.name} 仍写有已失效的「{needle}」"


class TestTextComparisonDocs:
    """delta / difftastic / WinMerge 对标后，源文与四语必须写清新控件和边界。"""

    SOURCE_NEEDLES = (
        "跳转到差异组", "行内词级高亮", "结构差异", "ZIP 文件对比",
        "解析失败", "ReDoS", "100 个文件",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("跳转到差异组", "行内词级高亮", "结构差异", "ZIP 文件对比", "解析失败", "ReDoS", "100 个文件"),
        "en-US": ("change group", "inline word highlight", "structural diff", "ZIP file compare", "parse errors", "ReDoS", "100 files"),
        "zh-TW": ("跳轉到差異組", "行內詞級高亮", "結構差異", "ZIP 檔案對比", "解析失敗", "ReDoS", "100 個檔案"),
        "ko-KR": ("변경 그룹", "인라인 단어 강조", "구조 비교", "ZIP 파일 비교", "파싱 실패", "ReDoS", "100개 파일"),
    }

    def test_source_mentions_new_capabilities_and_limits(self):
        text = _text(_source_docs()["text_comparison"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文文本对比说明缺「{needle}」"

    def test_every_locale_mentions_new_capabilities_and_limits(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["text_comparison"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} 文本对比说明缺「{needle}」"


class TestTextComparisonDocsNoStaleTabs:
    """文本对比实际有 6 个标签，演示文档不能再写「四个标签」。"""

    def test_no_stale_four_tabs_claim(self):
        stale = ("上面四个标签", "Four tabs on top")
        for path in (
            ROOT / "docs" / "SCREENSHOTS.md",
            ROOT / "docs" / "SCREENSHOTS.zh-CN.md",
        ):
            text = path.read_text(encoding="utf-8")
            for needle in stale:
                assert needle not in text, f"{path.name} 仍写有已失效的「{needle}」"


class TestCryptoDocs:
    """CyberChef / Ciphey / VeraCrypt 对标后，源文与四语必须写清新能力和边界。"""

    SOURCE_NEEDLES = (
        "智能解码", "配方流水线", "Auto Bake", "PIM", "密钥文件", "线索子串",
        "人工复核", "20,000 字符", "6 步", "不兼容 VeraCrypt",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("智能解码", "配方流水线", "Auto Bake", "PIM", "密钥文件", "线索子串", "人工复核", "20,000", "6 步", "不兼容 VeraCrypt"),
        "en-US": ("Smart decode", "recipe pipeline", "Auto Bake", "PIM", "keyfile", "crib", "human review", "20,000", "6 steps", "not compatible with VeraCrypt"),
        "zh-TW": ("自動解碼", "配方流水線", "Auto Bake", "PIM", "金鑰檔案", "線索子串", "人工覆核", "20,000", "6 步", "不相容 VeraCrypt"),
        "ko-KR": ("자동 디코딩", "레시피 파이프라인", "Auto Bake", "PIM", "키 파일", "단서 문자열", "수동 검토", "20,000", "6단계", "VeraCrypt 호환 아님"),
    }

    def test_source_mentions_new_capabilities_and_limits(self):
        text = _text(_source_docs()["crypto_tools"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文加密工具说明缺「{needle}」"

    def test_every_locale_mentions_new_capabilities_and_limits(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["crypto_tools"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} 加密工具说明缺「{needle}」"


class TestWordCounterDocs:
    """Text-Statistics / text-count 对标后，源文与四语必须写清新能力和边界。"""

    SOURCE_NEEDLES = (
        "可读性与渠道", "Flesch", "音节", "平假名", "片假名",
        "café", "社交渠道", "Unicode 字符数粗算",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("可读性与渠道", "Flesch", "音节", "平假名", "片假名", "café", "社交渠道", "Unicode 字符数粗算"),
        "en-US": ("Readability & channels", "Flesch", "syllables", "hiragana", "katakana", "café", "social platforms", "Unicode characters"),
        "zh-TW": ("可讀性與管道", "Flesch", "音節", "平假名", "片假名", "café", "社交管道", "Unicode 字元數"),
        "ko-KR": ("가독성 및 채널", "Flesch", "음절", "히라가나", "가타카나", "café", "소셜 채널", "유니코드 문자 수"),
    }

    def test_source_mentions_new_capabilities_and_limits(self):
        text = _text(_source_docs()["word_counter"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文字数统计说明缺「{needle}」"

    def test_every_locale_mentions_new_capabilities_and_limits(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["word_counter"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} 字数统计说明缺「{needle}」"


class TestJsonDocs:
    """json_repair / json-formatter / JSONify 对标后，源文与四语必须写清能力和边界。"""

    SOURCE_NEEDLES = (
        "容错修复", "修复动作", "人工复核", "20 万字符", "结构统计", "子串搜索",
        "忽略数组顺序", "仅比较结构", "差异筛选", "实时查询", "默认关闭",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("容错修复", "修复动作", "人工复核", "20 万字符", "结构统计", "子串搜索", "忽略数组顺序", "仅比较结构", "差异筛选", "实时查询", "默认关闭"),
        "en-US": ("Repair JSON", "repair action", "human review", "200,000", "Structure stats", "substring search", "array order", "structure only", "diff filter", "Live query", "off by default"),
        "zh-TW": ("容錯修復", "修復動作", "人工覆核", "20 萬字元", "結構統計", "子字串搜尋", "忽略陣列順序", "僅比較結構", "差異篩選", "即時查詢", "預設關閉"),
        "ko-KR": ("복구", "복구 동작", "검토", "20만 자", "구조 통계", "부분 문자열 검색", "배열 순서 무시", "구조만 비교", "차이 필터", "실시간 쿼리", "기본 꺼짐"),
    }

    def test_source_mentions_new_capabilities_and_limits(self):
        text = "\n".join(
            _text(_source_docs()[name]) for name in ("json_parser", "json_comparison", "jsonpath_tool")
        )
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文 JSON 说明缺「{needle}」"

    def test_every_locale_mentions_new_capabilities_and_limits(self):
        for locale in LOCALES:
            docs = _locale_docs(locale)
            text = "\n".join(
                _text(docs[name]) for name in ("json_parser", "json_comparison", "jsonpath_tool")
            )
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} JSON 说明缺「{needle}」"


class TestIpDocs:
    """MyIP / ip2region / weppos/whois 对标后，源文与四语都要写清 IP 语义层的能力和边界。"""

    SOURCE_NEEDLES = (
        "IP 语义层", "子网计算", "EUI-64", "日志提取 IP", "归属对照", "WHOIS 解析", "20 万字符",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("IP 语义层", "子网计算", "EUI-64", "日志提取 IP", "归属对照", "WHOIS 解析", "20 万字符"),
        "en-US": ("IP semantics", "Subnet math", "EUI-64", "Log IP extraction", "Region comparison", "WHOIS parsing", "200,000 characters"),
        "zh-TW": ("IP 語義層", "子網計算", "EUI-64", "日誌提取 IP", "歸屬對照", "WHOIS 解析", "20 萬字元"),
        "ko-KR": ("IP 시맨틱", "서브넷 계산", "EUI-64", "로그 IP 추출", "귀속 비교", "WHOIS 구문 분석", "20만 자"),
    }

    def test_source_mentions_ip_semantics_and_limits(self):
        text = _text(_source_docs()["ip_domain_query"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文 IP 说明缺「{needle}」"

    def test_every_locale_mentions_ip_semantics_and_limits(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["ip_domain_query"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} IP 说明缺「{needle}」"


class TestApiSecurityDocs:
    """Strix / Astra / VulnAPI 对标后，源文与四语都要写清安全语义层能力和诚实边界。"""

    SOURCE_NEEDLES = (
        "安全语义层", "攻击面发现", "CVSS", "认证流覆盖", "CI 门禁", "密钥",
        "不发请求", "不是官方 CVSS", "env/file/command/oauth2",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("安全语义层", "攻击面发现", "CVSS", "认证流覆盖", "CI 门禁", "密钥", "不发请求", "不是官方 CVSS", "env/file/command/oauth2"),
        "en-US": ("Security semantics", "attack-surface", "CVSS", "auth-flow", "CI gates", "secret", "no requests", "not official CVSS", "env/file/command/oauth2"),
        "zh-TW": ("安全語義層", "攻擊面發現", "CVSS", "認證流覆蓋", "CI 門禁", "密鑰", "不發請求", "不是官方 CVSS", "env/file/command/oauth2"),
        "ko-KR": ("보안 시맨틱", "공격 표면", "CVSS", "인증 흐름", "CI 게이트", "시크릿", "요청이나 공격을 실행하지", "공식 CVSS가 아니", "env/file/command/oauth2"),
    }

    def test_source_mentions_security_semantics_and_limits(self):
        text = _text(_source_docs()["api_security_test"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文安全说明缺「{needle}」"

    def test_every_locale_mentions_security_semantics_and_limits(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["api_security_test"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} 安全说明缺「{needle}」"


class TestInterfaceDevDocs:
    """Swagger UI / Scalar / MSW / Karate 对标后，源文与四语都要写清 API 协作语义层能力和诚实边界。"""

    SOURCE_NEEDLES = (
        "API 协作语义层", "规范体检", "示例语言", "Mock 场景", "Karate",
        "不发请求", "不是官方 Schema 校验", "不解析 `$ref`", "不执行用户脚本",
    )
    LOCALE_NEEDLES = {
        "zh-CN": ("API 协作语义层", "规范体检", "示例语言", "Mock 场景", "Karate", "不发请求", "不是官方 Schema 校验", "不解析 $ref", "不执行用户脚本"),
        "en-US": ("API collaboration semantics", "spec dialect", "multi-language example", "mock scenario", "Karate", "no requests", "not an official schema validator", "does not resolve $ref", "no user-script execution"),
        "zh-TW": ("API 協作語義層", "規範體檢", "範例語言", "Mock 場景", "Karate", "不發請求", "不是官方 Schema 校驗", "不解析 $ref", "不執行使用者指令碼"),
        "ko-KR": ("API 협업 시맨틱", "호환성 검사", "다국어 예제", "목 시나리오", "Karate", "요청", "공식 Schema 검증기가 아니", "$ref를 해석하지", "스크립트 실행"),
    }

    def test_source_mentions_api_dev_semantics_and_limits(self):
        text = _text(_source_docs()["interface_dev_tools"])
        for needle in self.SOURCE_NEEDLES:
            assert needle in text, f"源文接口研发说明缺「{needle}」"

    def test_every_locale_mentions_api_dev_semantics_and_limits(self):
        for locale in LOCALES:
            text = _text(_locale_docs(locale)["interface_dev_tools"])
            for needle in self.LOCALE_NEEDLES[locale]:
                assert needle.lower() in text.lower(), f"{locale} 接口研发说明缺「{needle}」"
