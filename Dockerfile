# QA Toolkit container image
# Build:  docker build -t qa-toolkit:local .
# Run:    docker run --rm -p 8501:8501 qa-toolkit:local
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# 系统依赖：OCR（pytesseract）、PDF 预览（pdf2image/poppler）、OpenCV（libgl1）
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-chi-sim \
        poppler-utils \
        libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装 Python 依赖，利用镜像层缓存
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 应用源码与静态资源
COPY streamlit_app.py ./
COPY src/ ./src/
COPY assets/ ./assets/
COPY examples/ ./examples/
COPY workspace/ ./workspace/
COPY pytest.ini ./
COPY .streamlit/config.toml ./.streamlit/config.toml

# 非 root 运行
RUN useradd --create-home --shell /bin/bash app \
    && chown -R app:app /app
USER app

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=3)" || exit 1

CMD ["streamlit", "run", "streamlit_app.py", \
     "--server.address=0.0.0.0", "--server.port=8501", \
     "--server.headless=true", "--browser.gatherUsageStats=false"]
