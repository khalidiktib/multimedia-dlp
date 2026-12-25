FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HOME=/tmp
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-fra libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.torch.txt requirements.phase9.txt ./
RUN python -m pip install --index-url https://download.pytorch.org/whl/cpu -r requirements.torch.txt \
    && python -m pip install -r requirements.phase9.txt \
    && python -m pip check
COPY src/ ./src/
COPY configs/ ./configs/
RUN mkdir -p /app/models && chown -R 10001:10001 /app
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=60s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3).read()"]
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
