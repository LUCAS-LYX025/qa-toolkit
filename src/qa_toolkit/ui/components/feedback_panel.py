import streamlit as st
import html
import re
from qa_toolkit.config.constants import TOOL_CATEGORIES
from qa_toolkit.core.i18n import t, th
from qa_toolkit.support.feedback_store import FeedbackStore

# === 留言反馈区域 ===

# 反馈只写本机 SQLite，没有任何上报通道；文案必须与数据流向一致（#586）。
# 想让维护者看到的唯一出口是 GitHub Issues，面板里显式给出。
GITHUB_ISSUES_URL = "https://github.com/LUCAS-LYX025/qa-toolkit/issues"


def _render_local_only_notice() -> None:
    """面板顶部的诚实声明 + 维护者可见通道入口。"""
    st.markdown(
        f"""
        <div style='
            border: 1px solid var(--color-line);
            border-left: 4px solid var(--color-warning-500);
            border-radius: 12px;
            padding: 12px 16px;
            margin: 8px 0 14px 0;
            background: rgba(var(--rgb-white), 0.72);
            color: var(--color-ink-soft);
            font-size: 0.92rem;
            line-height: 1.7;
        '>
            {th("反馈只保存在你自己的电脑上（workspace/feedback.sqlite3），不会上传、维护者看不到。")}
            {th("想让维护者看到？请到 GitHub Issues 提交")}：
            <a href="{GITHUB_ISSUES_URL}" target="_blank" rel="noopener noreferrer">{GITHUB_ISSUES_URL}</a>
        </div>
        """,
        unsafe_allow_html=True,
    )


class FeedbackSection:
    def __init__(self):
        self.feedback_store = FeedbackStore()
        self.initialize_feedback_data()

    def initialize_feedback_data(self):
        """初始化反馈数据"""
        self._sync_feedback_cache()

    def _sync_feedback_cache(self):
        feedbacks = self.feedback_store.list_feedbacks()
        st.session_state.user_feedbacks = feedbacks
        st.session_state.feedback_count = len(feedbacks)
        return feedbacks

    def _persist_feedback(self, feedback_record):
        stored_record = self.feedback_store.add_feedback(feedback_record)
        self._sync_feedback_cache()
        return stored_record

    def _get_feedbacks(self):
        return st.session_state.get("user_feedbacks", [])

    def _render_tool_feedback_summary(self, tool_name, target):
        feedbacks = self._get_feedbacks()
        tool_feedback_count = len([fb for fb in feedbacks if fb.get("tool_name") == tool_name])
        total_feedback_count = len(feedbacks)

        target.markdown(
            f"""
            <div style="
                background:
                    radial-gradient(circle at top right, rgba(var(--rgb-accent), 0.12), rgba(var(--rgb-accent), 0) 34%),
                    linear-gradient(145deg, rgba(247,249,253,0.98) 0%, rgba(238,243,250,0.98) 56%, rgba(247,239,223,0.98) 100%);
                border: 1px solid var(--color-line);
                border-radius: 20px;
                padding: 18px 20px;
                margin: 10px 0 14px 0;
                box-shadow:
                    inset 0 1px 0 rgba(var(--rgb-white), 0.88),
                    0 14px 28px rgba(var(--rgb-ink-shadow), 0.08);
            ">
                <div style="font-size: 12px; font-weight: 700; color: var(--color-warning-600); text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 6px;">
                    {th("用户反馈")}
                </div>
                <div style="font-size: 18px; font-weight: 700; color: var(--color-ink); margin-bottom: 6px;">
                    {th("刚用完「{tool}」？给个快速反馈", tool=html.escape(str(t(tool_name))))}
                </div>
                <div style="font-size: 14px; color: var(--color-ink-mute); line-height: 1.7;">
                    {th("详细表单改成弹出式，不再占一整段页面。当前工具已收到 {n} 条反馈，全站累计 {m} 条。", n=tool_feedback_count, m=total_feedback_count)}
                    {th("反馈只保存在本机，不会上传。")}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    def _render_feedback_stats(self, target=None):
        """渲染反馈统计信息"""
        feedbacks = self._get_feedbacks()
        host = target.container() if target is not None else st.container()

        with host:
            col_stat1, col_stat2, col_stat3, col_stat4 = st.columns(4)
            with col_stat1:
                st.metric("总反馈数", len(feedbacks))
            with col_stat2:
                suggestion_count = len([fb for fb in feedbacks if fb.get('type') == '功能建议'])
                st.metric("功能建议", suggestion_count)
            with col_stat3:
                issue_count = len([fb for fb in feedbacks if fb.get('type') == '问题反馈'])
                st.metric("问题反馈", issue_count)
            with col_stat4:
                avg_rating = sum([fb.get('rating', 0) for fb in feedbacks]) / len(feedbacks) if feedbacks else 0
                st.metric("平均评分", f"{avg_rating:.1f}/5")

    def render_tool_feedback_bar(self, tool_name):
        """渲染贴近当前工具的轻量反馈入口。"""
        st.markdown('<div id="tool-feedback-anchor"></div>', unsafe_allow_html=True)
        st.markdown("---")
        summary_placeholder = st.empty()
        tool_key = self._tool_key(tool_name)

        action_col1, action_col2, action_col3, action_col4 = st.columns(4)
        with action_col1:
            if st.button("👍 有帮助", key=f"feedback_helpful_{tool_key}", use_container_width=True):
                self._record_quick_feedback(tool_name, reaction="有帮助")
        with action_col2:
            with st.popover("👎 没帮助", use_container_width=True):
                self._render_compact_feedback_form(
                    tool_name=tool_name,
                    default_mode="issue",
                    form_key=f"feedback_issue_{tool_key}",
                )
        with action_col3:
            with st.popover("💡 提建议", use_container_width=True):
                self._render_compact_feedback_form(
                    tool_name=tool_name,
                    default_mode="suggestion",
                    form_key=f"feedback_suggestion_{tool_key}",
                )
        with action_col4:
            with st.popover("🕘 最近反馈", use_container_width=True):
                recent_tool_feedbacks = [
                    fb for fb in reversed(st.session_state.user_feedbacks) if fb.get("tool_name") == tool_name
                ][:3]
                if recent_tool_feedbacks:
                    st.caption("只展示当前工具最近 3 条反馈。")
                    for feedback in recent_tool_feedbacks:
                        self._render_feedback_card(feedback, compact=True)
                else:
                    st.caption("当前工具还没有反馈记录。")

        self._render_tool_feedback_summary(tool_name, summary_placeholder)

    def render_feedback_section(self):
        """渲染完整的留言反馈区域"""
        st.markdown("---")
        st.markdown("### 💬 用户体验反馈区")
        # 先声明数据流向，再收反馈（#586：文案必须与「只写本机」一致）
        _render_local_only_notice()
        stats_placeholder = st.empty()

        # 反馈提交区域
        self._render_feedback_form()

        # 显示反馈统计
        self._render_feedback_stats(stats_placeholder)

        # 显示历史反馈
        self._render_feedback_history()

        # 页脚信息
        self._render_footer()

    def _render_feedback_form(self):
        """渲染反馈提交表单"""
        with st.expander("📝 点击这里分享您的建议或需求", expanded=False):
            st.markdown("""
            <div style='
                background:
                    radial-gradient(circle at top right, rgba(var(--rgb-accent), 0.12), rgba(var(--rgb-accent), 0) 34%),
                    linear-gradient(145deg, rgba(247,249,253,0.98) 0%, rgba(238,243,250,0.98) 56%, rgba(247,239,223,0.98) 100%);
                padding: 20px;
                border-radius: 16px;
                border: 1px solid var(--color-line);
                border-left: 4px solid var(--color-warning-400);
                box-shadow: inset 0 1px 0 rgba(var(--rgb-white), 0.88);
            '>
                <h4 style='color: var(--color-ink); margin-top: 0;'>💡 记录下来，方便整理</h4>
                <p style='color: var(--color-ink-mute); margin-bottom: 15px;'>
                    这些内容只保存在本机，供你自己回顾；想让维护者看到请走 GitHub Issues：
                </p>
                <ul style='color: var(--color-ink-mute);'>
                    <li>使用过程中遇到的任何问题</li>
                    <li>希望新增的功能或工具</li>
                    <li>界面或交互的优化建议</li>
                    <li>任何其他想法或需求</li>
                </ul>
            </div>
            """, unsafe_allow_html=True)

            # 反馈表单
            with st.form(key="feedback_form"):
                col1, col2 = st.columns(2)

                with col1:
                    feedback_type = st.selectbox(
                        t("反馈类型 *"),
                        ["功能建议", "问题反馈", "体验优化", "新工具需求", "其他"],
                        format_func=t,
                        help=t("请选择最符合您反馈的类别")
                    )
                    nickname = st.text_input(
                        t("昵称（可选）"),
                        placeholder=t("如何称呼您"),
                        help=t("可以留下昵称或匿名")
                    )

                with col2:
                    urgency = st.radio(
                        t("紧急程度"),
                        ["一般", "重要", "紧急"],
                        horizontal=True,
                        format_func=t,
                        help=t("请选择问题的紧急程度")
                    )
                    rating = st.slider(
                        t("整体满意度 *"),
                        1, 5, 4,
                        help=t("1分-很不满意，5分-非常满意")
                    )

                feedback_content = st.text_area(
                    t("详细反馈内容 *"),
                    height=150,
                    placeholder=t("请详细描述您的建议、遇到的问题或需求..."),
                    help=t("请尽可能详细地描述，这将帮助我们更好地理解您的需求")
                )

                # 表单提交按钮
                submitted = st.form_submit_button(t("📤 记录反馈"), use_container_width=True)

                if submitted:
                    self._handle_feedback_submission(feedback_type, urgency, rating, feedback_content, nickname)

    def _render_compact_feedback_form(self, tool_name, default_mode, form_key):
        mode = default_mode
        default_type = "问题反馈" if mode == "issue" else "功能建议"
        default_rating = 2 if mode == "issue" else 4
        placeholder = (
            "哪里不符合预期？最好附上操作步骤、输入示例和期望结果。"
            if mode == "issue"
            else "希望新增什么能力？用在什么场景？"
        )

        # popover 空间有限，用精简声明；提交入口必须先声明数据流向（#586）
        st.caption(t("反馈只保存在本机，不会上传。"))
        st.caption(t("当前工具: `{name}`，提交时间和工具名会自动记录。", name=t(tool_name)))
        with st.form(key=form_key):
            col1, col2 = st.columns(2)
            with col1:
                feedback_type = st.selectbox(
                    t("反馈类型"),
                    ["功能建议", "问题反馈", "体验优化", "新工具需求", "其他"],
                    index=["功能建议", "问题反馈", "体验优化", "新工具需求", "其他"].index(default_type),
                    format_func=t,
                    key=f"{form_key}_type",
                )
                nickname = st.text_input(t("昵称（可选）"), placeholder=t("匿名也可以"), key=f"{form_key}_nickname")
            with col2:
                urgency = st.radio(
                    t("紧急程度"),
                    ["一般", "重要", "紧急"],
                    horizontal=True,
                    format_func=t,
                    key=f"{form_key}_urgency",
                )
                rating = st.slider(t("当前满意度"), 1, 5, default_rating, key=f"{form_key}_rating")

            feedback_content = st.text_area(
                t("反馈内容"),
                height=140,
                placeholder=t(placeholder),
                key=f"{form_key}_content",
            )

            submitted = st.form_submit_button(t("记录反馈"), use_container_width=True)

            if submitted:
                self._handle_feedback_submission(
                    feedback_type,
                    urgency,
                    rating,
                    feedback_content,
                    nickname,
                    tool_name=tool_name,
                    source="compact_popover",
                )

    def _tool_key(self, tool_name):
        return re.sub(r"\W+", "_", tool_name).strip("_").lower() or "tool"

    def _record_quick_feedback(self, tool_name, reaction):
        self._persist_feedback({
            'type': "快速反馈",
            'urgency': "一般",
            'rating': 5 if reaction == "有帮助" else 2,
            'content': f"用户对「{tool_name}」给出快速反馈：{reaction}",
            'nickname': "匿名用户",
            'tool_name': tool_name,
            'source': "quick_action",
            'reaction': reaction,
        })
        st.success(f'{t("已记录到本机反馈记录")}（{reaction} · {tool_name}）')

    def _handle_feedback_submission(self, feedback_type, urgency, rating, content, nickname, tool_name=None, source="full_page"):
        """处理反馈提交"""
        if not content.strip():
            st.error("❌ 请填写反馈内容")
            return False

        if not rating:
            st.error("❌ 请选择满意度评分")
            return False

        # 创建反馈记录
        feedback_record = self._persist_feedback({
            'type': feedback_type,
            'urgency': urgency,
            'rating': rating,
            'content': content,
            'nickname': nickname or "匿名用户",
            'tool_name': tool_name,
            'source': source,
        })

        st.success(t("已保存到本机反馈记录"))

        st.info(f"""
        **{t("反馈摘要")}：**
        - {t("类型")}：{feedback_type}
        - {t("工具")}：{tool_name or t("全局反馈")}
        - {t("紧急程度")}：{urgency}
        - {t("满意度")}：{rating}/5
        - {t("内容长度")}：{len(content)}
        - {t("提交时间")}：{feedback_record['timestamp']}
        """)

        # 本机记录不会外发；给一条通往维护者的显式出口（#586）
        st.caption(
            f'{t("想让维护者看到？请到 GitHub Issues 提交")}：'
            f"[{GITHUB_ISSUES_URL}]({GITHUB_ISSUES_URL})"
        )

        # 复制 Issue 草稿：一键带走格式化内容，避免再手打一遍
        issue_draft = (
            f"### {t('反馈摘要')}\n\n"
            f"- {t('类型')}: {feedback_type}\n"
            f"- {t('工具')}: {tool_name or t('全局反馈')}\n"
            f"- {t('紧急程度')}: {urgency}\n"
            f"- {t('满意度')}: {rating}/5\n\n"
            f"### {t('详细反馈内容')}\n\n{content}\n"
        )
        st.code(issue_draft, language="markdown")
        return True

    def _render_feedback_history(self):
        """渲染历史反馈记录"""
        if not st.session_state.user_feedbacks:
            st.info("""
            📝 **还没有反馈记录**

            您将是第一个分享建议的用户！您的反馈将帮助我们一起改进这个工具集。
            """)
            return

        st.markdown("### 📋 历史反馈记录")

        # 筛选选项
        col_filter1, col_filter2, col_filter3 = st.columns(3)
        with col_filter1:
            filter_type = st.selectbox("筛选类型",
                                       ["全部"] + list(set([fb['type'] for fb in st.session_state.user_feedbacks])))
        with col_filter2:
            filter_urgency = st.selectbox("筛选紧急程度", ["全部"] + list
            (set([fb['urgency'] for fb in st.session_state.user_feedbacks])))
        with col_filter3:
            sort_order = st.selectbox("排序方式", ["最新优先", "最早优先", "评分最高", "评分最低"])

        # 获取筛选后的反馈
        filtered_feedbacks = self._get_filtered_feedbacks(filter_type, filter_urgency, sort_order)

        # 显示反馈
        for feedback in filtered_feedbacks:
            self._render_feedback_card(feedback)

    def _get_filtered_feedbacks(self, filter_type, filter_urgency, sort_order):
        """获取筛选和排序后的反馈列表"""
        filtered_feedbacks = st.session_state.user_feedbacks.copy()

        # 筛选
        if filter_type != "全部":
            filtered_feedbacks = [fb for fb in filtered_feedbacks if fb['type'] == filter_type]

        if filter_urgency != "全部":
            filtered_feedbacks = [fb for fb in filtered_feedbacks if fb['urgency'] == filter_urgency]

        # 排序
        if sort_order == "最新优先":
            filtered_feedbacks.sort(key=lambda x: x['timestamp'], reverse=True)
        elif sort_order == "最早优先":
            filtered_feedbacks.sort(key=lambda x: x['timestamp'])
        elif sort_order == "评分最高":
            filtered_feedbacks.sort(key=lambda x: x['rating'], reverse=True)
        elif sort_order == "评分最低":
            filtered_feedbacks.sort(key=lambda x: x['rating'])

        return filtered_feedbacks

    def _render_feedback_card(self, feedback, compact=False):
        """渲染单个反馈卡片"""
        # 根据紧急程度设置颜色
        urgency_color = {
            "一般": "var(--color-success-600)",
            "重要": "var(--color-warning-500)",
            "紧急": "var(--color-error-600)"
        }.get(feedback['urgency'], "var(--color-ink-mute)")

        # 根据评分设置星星
        stars = "⭐" * feedback['rating'] + "☆" * (5 - feedback['rating'])
        tool_badge = f" · {feedback['tool_name']}" if feedback.get("tool_name") else ""
        content = feedback['content']
        if compact and len(content) > 120:
            content = content[:117] + "..."
        nickname = html.escape(str(feedback['nickname']))
        meta_text = html.escape(f"{feedback['type']}{tool_badge} · {feedback['urgency']}")
        safe_content = html.escape(str(content))
        safe_timestamp = html.escape(str(feedback['timestamp']))

        with st.container():
            st.markdown(f"""
            <div style='
                background:
                    radial-gradient(circle at top right, rgba(var(--rgb-accent), 0.08), rgba(var(--rgb-accent), 0) 32%),
                    linear-gradient(145deg, rgba(var(--rgb-white), 0.96) 0%, rgba(247,239,223,0.76) 100%);
                padding: 15px; 
                border-radius: 16px; 
                border-left: 4px solid {urgency_color};
                margin: 10px 0;
                border: 1px solid rgba(213, 220, 232, 0.86);
                box-shadow:
                    inset 0 1px 0 rgba(var(--rgb-white), 0.86),
                    0 10px 20px rgba(var(--rgb-ink-shadow), 0.08);
            '>
                <div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;'>
                    <div>
                        <strong>{nickname}</strong>
                        <span style='color: {urgency_color}; font-size: 0.9em; margin-left: 10px;'>
                            {meta_text}
                        </span>
                    </div>
                    <div style='color: var(--color-ink-mute); font-size: 0.8em;'>
                        {safe_timestamp}
                    </div>
                </div>
                <div style='color: var(--color-ink); margin-bottom: 10px;'>
                    {safe_content}
                </div>
                <div style='color: var(--color-warning-500); font-size: 0.9em;'>
                    {stars} ({feedback['rating']}/5)
                </div>
            </div>
            """, unsafe_allow_html=True)

    def _render_footer(self):
        """渲染页脚信息"""
        st.markdown("---")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown("**🛠️ 工具总数**")
            st.markdown(f"<h3 style='text-align: center; color: var(--color-ink);'>{len(TOOL_CATEGORIES)}</h3>",
                        unsafe_allow_html=True)
        with col2:
            st.markdown("**📈 用户反馈**")
            st.markdown(f"<h3 style='text-align: center; color: var(--color-brand-700);'>{len(st.session_state.user_feedbacks)}</h3>",
                        unsafe_allow_html=True)
        with col3:
            st.markdown("**💝 感谢使用**")
            st.markdown("<h3 style='text-align: center; color: var(--color-copper-600);'>❤️</h3>", unsafe_allow_html=True)

        st.markdown(f"""
        <div style='text-align: center; color: var(--color-ink-mute); margin-top: 20px;'>
            <small>{th("感谢使用！反馈记录只保存在本机；想让维护者看到请到 GitHub Issues 提交。")}</small>
        </div>
        """, unsafe_allow_html=True)
