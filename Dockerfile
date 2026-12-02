# QA Toolkit container image —— 多阶段目标：
#
#   docker build --target ui  -t qa-toolkit:ui  .     # Streamlit 界面（默认 target）
#   docker build --target cli -t qa-toolkit:cli .     # 纯 CLI，无 UI 栈 / OCR / 资产
#   docker build             -t qa-toolkit:local .   # 等价于 ui，兼容旧命令
#
# 分层思路：依赖清单先 COPY 再安装，源码改动不会让 600 MB 依赖层失效；
# cli / ui 共用 base，但各自只装自己需要的依赖，互不背负对方的体积。
# 所有 COPY 都带 --chown，省掉旧版 `chown -R app:app /app` 那个 107 MB 独立层。

# ---------------------------------------------------------------- base
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    QA_TOOLKIT_ROOT=/app

WORKDIR /app

# QA_TOOLKIT_ROOT 让 paths.py 的 assets / workspace 落到 /app（app 用户可写），
# 而不是 pip 安装后的 /usr/local/lib/python3.12 —— 后者对非 root 只读，旧镜像里
# `import qa_toolkit.paths` 会直接抛 PermissionError，导致 run/replay/bundle-report
# 实际全跑不了。这里只 chown 空目录，本身几乎不占层。
RUN useradd --create-home --shell /bin/bash app \
    && mkdir -p /app/workspace/reports /app/workspace/uploads /app/workspace/api_cases \
    && chown app:app /app /app/workspace /app/workspace/reports \
              /app/workspace/uploads /app/workspace/api_cases

# ---------------------------------------------------------------- 依赖层
FROM base AS deps-core
COPY requirements-core.txt ./
RUN pip install --no-cache-dir -r requirements-core.txt

FROM deps-core AS deps-ui
# requirements-ui.txt 内部 `-r requirements-core.txt`；core 已装，pip 会跳过已满足项。
COPY requirements-core.txt requirements-ui.txt ./
RUN pip install --no-cache-dir -r requirements-ui.txt

# ---------------------------------------------------------------- CLI target
FROM deps-core AS cli
COPY --chown=app:app pyproject.toml README.md LICENSE ./
COPY --chown=app:app src/ ./src/
# 只装包本身（依赖已在 deps-core 装好），带上 console_script 与 package-data。
RUN pip install --no-cache-dir --no-deps .
USER app
ENTRYPOINT ["qa-toolkit"]
CMD ["--help"]

# ---------------------------------------------------------------- UI target（默认）
FROM deps-ui AS ui
# OCR 只有 17 个工具页里的「测试用例生成器」用得到，CLI target 不装。
# pdf2image / opencv 已移除，poppler-utils 与 libgl1 不再需要。
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-chi-sim \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=app:app pyproject.toml README.md LICENSE ./
COPY --chown=app:app streamlit_app.py ./
COPY --chown=app:app src/ ./src/
# 只带运行时真正需要的资产：字体给图片水印工具，图片给作者资料页。
# README 演示截图（assets/images/screenshots）与 macOS 版 tesseract 二进制
# 由 .dockerignore 排除，不进镜像。
COPY --chown=app:app assets/fonts/ ./assets/fonts/
COPY --chown=app:app assets/images/ ./assets/images/
COPY --chown=app:app .streamlit/config.toml ./.streamlit/config.toml

RUN pip install --no-cache-dir --no-deps .

USER app
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=3)" || exit 1
CMD ["streamlit", "run", "streamlit_app.py", \
     "--server.address=0.0.0.0", "--server.port=8501", \
     "--server.headless=true", "--browser.gatherUsageStats=false"]
