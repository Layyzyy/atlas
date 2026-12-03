FROM python:3.11.14-slim
RUN pip install --no-cache-dir uv==0.9.17
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY examples ./examples
COPY docs/evaluation.md ./docs/evaluation.md
RUN uv sync --frozen --no-dev \
    && groupadd --gid 10001 atlas && useradd --uid 10001 --gid 10001 --no-create-home atlas
ENV PATH="/app/.venv/bin:$PATH" HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8501
USER 10001:10001
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=45s --retries=3 \
    CMD python -c "import os,urllib.request; r=urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8501')+'/_stcore/health',timeout=3); assert r.status==200"
CMD ["python", "-m", "atlas.cloud.start"]
