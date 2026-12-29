# Multi-stage Dockerfile for RAG Service
# Optimized for maximum layer caching

# =========================
# Stage 1: Base with system deps (shared by all stages)
# =========================
FROM python:3.11-slim AS base-deps

# Install common system dependencies + Playwright browser deps
# Combining all apt operations into one layer for better caching
RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources 2>/dev/null || \
    sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list && \
    apt-get update && apt-get install -y --no-install-recommends \
    # Build tools
    build-essential \
    curl \
    libpq-dev \
    libmagic1 \
    # Playwright/Chromium dependencies (pre-install to avoid playwright install-deps)
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libdbus-1-3 \
    libxkbcommon0 \
    libatspi2.0-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Install Poetry (cached layer)
RUN pip install --no-cache-dir --retries 10 --timeout 60 poetry==2.1.2 -i https://mirrors.aliyun.com/pypi/simple/

# =========================
# Stage 2: Python dependencies builder
# =========================
FROM base-deps AS builder

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=1 \
    POETRY_VIRTUALENVS_CREATE=1 \
    POETRY_CACHE_DIR=/tmp/poetry_cache
ENV POETRY_REQUESTS_TIMEOUT=180 \
    POETRY_INSTALLER_MAX_WORKERS=2 \
    PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/

WORKDIR /app

# Create venv (pip installs below will target it via PATH)
RUN python -m venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"

# Copy ONLY dependency files first (for better caching)
COPY pyproject.toml poetry.lock* ./
COPY requirements.lock.txt ./

# Install only production dependencies into .venv
# Use BuildKit cache mount for faster rebuilds
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ aiofiles==25.1.0 aiohappyeyeballs==2.6.1 aiohttp==3.13.3 aiosignal==1.4.0 aiosqlite==0.22.1 alembic==1.18.1 alphashape==1.3.1 amqp==5.3.1 annotated-doc==0.0.4 annotated-types==0.7.0 anyio==4.12.1 async-timeout==5.0.1 asyncpg==0.30.0 attrs==25.4.0 backoff==2.2.1 beautifulsoup4==4.14.3 billiard==4.2.4 black==23.12.1 brotli==1.2.0 celery==5.6.2 certifi==2026.1.4 cffi==2.0.0 cfgv==3.5.0 chardet==5.2.0 charset-normalizer==3.4.4 click==8.3.1 click-didyoumean==0.3.1 click-log==0.4.0 click-plugins==1.1.1.2 click-repl==0.3.0 colorama==0.4.6 coverage==7.13.2 crawl4ai==0.7.8 cryptography==46.0.3 cssselect==1.3.0
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ dataclasses-json==0.6.7 deprecation==2.1.0 distlib==0.4.0 distro==1.9.0 docker==7.1.0 docx2txt==0.8 emoji==2.15.0 execnet==2.1.2 factory-boy==3.3.3 fake-http-header==0.3.5 fake-useragent==2.2.0 faker==40.1.2 fastapi==0.122.1 fastuuid==0.14.0 filelock==3.20.3 filetype==1.2.0 flake8==6.1.0 flower==2.0.1 frozenlist==1.8.0 fsspec==2026.1.0 greenlet==3.3.1 h11==0.16.0 h2==4.3.0 hf-xet==1.2.0 hpack==4.1.0 html5lib==1.1 httpcore==1.0.9 httptools==0.7.1 httpx==0.28.1 httpx-sse==0.4.3 huggingface-hub==1.3.4 humanize==4.15.0 hyperframe==6.1.0 identify==2.6.16 idna==3.11
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ importlib-metadata==8.7.1 iniconfig==2.3.0 isort==5.13.2 jinja2==3.1.6 jiter==0.12.0 joblib==1.5.3 jsonpatch==1.33 jsonpointer==3.0.0 jsonschema==4.26.0 jsonschema-specifications==2025.9.1 kombu==5.6.2 langchain==0.3.27 langchain-community==0.3.31 langchain-core==0.3.83 langchain-openai==0.3.35 langchain-postgres==0.0.15 langchain-text-splitters==0.3.11 langdetect==1.0.9 langsmith==0.6.5 lark==1.3.1 librt==0.7.8 litellm==1.80.0 lxml==5.4.0 mako==1.3.10 markdown-it-py==4.0.0 markupsafe==3.0.3 marshmallow==3.26.2 mccabe==0.7.0 mdurl==0.1.2 multidict==6.7.1 mypy==1.19.1 mypy-extensions==1.1.0 networkx==3.6.1 nltk==3.9.2 nodeenv==1.10.0
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ numpy==2.4.1 olefile==0.47 openai==1.109.1 orjson==3.11.5 packaging==25.0 patchright==1.57.2 pathspec==1.0.4 pgvector==0.2.5 pillow==12.1.0 platformdirs==4.5.1 playwright==1.57.0 pluggy==1.6.0 pre-commit==3.8.0 prometheus-client==0.19.0 prompt-toolkit==3.0.52 propcache==0.4.1 psutil==7.2.1 psycopg==3.3.2 psycopg-binary==3.3.2 psycopg-pool==3.3.0 psycopg2-binary==2.9.11 pycodestyle==2.11.1 pycparser==3.0 pydantic==2.12.5 pydantic-core==2.41.5 pydantic-settings==2.12.0 pyee==13.0.0 pyflakes==3.1.0 pygments==2.19.2 pyjwt==2.10.1 pyopenssl==25.3.0 pypdf==6.6.2 pytest==7.4.4 pytest-asyncio==0.21.2 pytest-cov==4.1.0
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ pytest-mock==3.15.1 pytest-xdist==3.8.0 python-dateutil==2.9.0.post0 python-docx==1.2.0 python-dotenv==1.2.1 python-iso639==2025.11.16 python-magic==0.4.27 python-multipart==0.0.6 python-oxmsg==0.0.2 pytz==2025.2 pyyaml==6.0.3 rank-bm25==0.2.2 rapidfuzz==3.14.3 redis==5.3.1 referencing==0.37.0 regex==2026.1.15 requests==2.32.5 requests-toolbelt==1.0.0 rich==14.3.1 rpds-py==0.30.0 rtree==1.4.1 scipy==1.17.0 shapely==2.1.2 shellingham==1.5.4 six==1.17.0 sniffio==1.3.1 snowballstemmer==2.2.0 socksio==1.0.0 soupsieve==2.8.3 sqlalchemy==2.0.46 starlette==0.50.0 structlog==23.3.0 tenacity==9.1.2 testcontainers==3.7.1
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ tf-playwright-stealth==1.2.0 tiktoken==0.12.0 tokenizers==0.22.2 tornado==6.5.4 tqdm==4.67.1 trimesh==4.11.1 typer-slim==0.21.1 typing-extensions==4.15.0 typing-inspect==0.9.0 typing-inspection==0.4.2 tzdata==2025.3 tzlocal==5.3.1 unstructured==0.18.27 unstructured-client==0.42.8 urllib3==2.6.3 uuid-utils==0.14.0 uvicorn==0.24.0.post1 uvloop==0.22.1 vine==5.1.0 virtualenv==20.36.1 watchfiles==1.1.1 wcwidth==0.5.0 webencodings==0.5.1 websockets==16.0 wrapt==2.0.1 xxhash==3.6.0 yarl==1.22.0 zipp==3.23.0 zstandard==0.25.0

# FAISS production retrieval deps (hardcoded install lists above do not read requirements.lock.txt)
RUN pip install --no-cache-dir faiss-cpu==1.9.0 scikit-learn==1.5.2 threadpoolctl==3.5.0

# Download NLTK data (cached layer)
RUN echo 'SKIP nltk data download (network)' && mkdir -p /app/nltk_data

# =========================
# Stage 3: Playwright browser download (separate for caching)
# =========================
FROM base-deps AS playwright-cache

ENV PATH="/app/.venv/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/playwright-browsers

WORKDIR /app

# Copy virtualenv from builder
COPY --from=builder /app/.venv /app/.venv

# Download Playwright browsers to a fixed path (NOT using cache mount here)
# This layer is cached and only rebuilds when base-deps or venv changes
RUN echo 'SKIP playwright install (offline dev build)' && mkdir -p /playwright-browsers

# =========================
# Stage 4: Development (keeps Poetry + dev deps)
# =========================
FROM base-deps AS development

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    POETRY_CACHE_DIR=/tmp/poetry_cache

WORKDIR /app

# Install additional dev system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    poppler-utils \
    tesseract-ocr \
    libreoffice-core \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency files
COPY pyproject.toml poetry.lock* ./
COPY requirements.lock.txt ./

# Install dependencies including dev
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ aiofiles==25.1.0 aiohappyeyeballs==2.6.1 aiohttp==3.13.3 aiosignal==1.4.0 aiosqlite==0.22.1 alembic==1.18.1 alphashape==1.3.1 amqp==5.3.1 annotated-doc==0.0.4 annotated-types==0.7.0 anyio==4.12.1 async-timeout==5.0.1 asyncpg==0.30.0 attrs==25.4.0 backoff==2.2.1 beautifulsoup4==4.14.3 billiard==4.2.4 black==23.12.1 brotli==1.2.0 celery==5.6.2 certifi==2026.1.4 cffi==2.0.0 cfgv==3.5.0 chardet==5.2.0 charset-normalizer==3.4.4 click==8.3.1 click-didyoumean==0.3.1 click-log==0.4.0 click-plugins==1.1.1.2 click-repl==0.3.0 colorama==0.4.6 coverage==7.13.2 crawl4ai==0.7.8 cryptography==46.0.3 cssselect==1.3.0
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ dataclasses-json==0.6.7 deprecation==2.1.0 distlib==0.4.0 distro==1.9.0 docker==7.1.0 docx2txt==0.8 emoji==2.15.0 execnet==2.1.2 factory-boy==3.3.3 fake-http-header==0.3.5 fake-useragent==2.2.0 faker==40.1.2 fastapi==0.122.1 fastuuid==0.14.0 filelock==3.20.3 filetype==1.2.0 flake8==6.1.0 flower==2.0.1 frozenlist==1.8.0 fsspec==2026.1.0 greenlet==3.3.1 h11==0.16.0 h2==4.3.0 hf-xet==1.2.0 hpack==4.1.0 html5lib==1.1 httpcore==1.0.9 httptools==0.7.1 httpx==0.28.1 httpx-sse==0.4.3 huggingface-hub==1.3.4 humanize==4.15.0 hyperframe==6.1.0 identify==2.6.16 idna==3.11
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ importlib-metadata==8.7.1 iniconfig==2.3.0 isort==5.13.2 jinja2==3.1.6 jiter==0.12.0 joblib==1.5.3 jsonpatch==1.33 jsonpointer==3.0.0 jsonschema==4.26.0 jsonschema-specifications==2025.9.1 kombu==5.6.2 langchain==0.3.27 langchain-community==0.3.31 langchain-core==0.3.83 langchain-openai==0.3.35 langchain-postgres==0.0.15 langchain-text-splitters==0.3.11 langdetect==1.0.9 langsmith==0.6.5 lark==1.3.1 librt==0.7.8 litellm==1.80.0 lxml==5.4.0 mako==1.3.10 markdown-it-py==4.0.0 markupsafe==3.0.3 marshmallow==3.26.2 mccabe==0.7.0 mdurl==0.1.2 multidict==6.7.1 mypy==1.19.1 mypy-extensions==1.1.0 networkx==3.6.1 nltk==3.9.2 nodeenv==1.10.0
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ numpy==2.4.1 olefile==0.47 openai==1.109.1 orjson==3.11.5 packaging==25.0 patchright==1.57.2 pathspec==1.0.4 pgvector==0.2.5 pillow==12.1.0 platformdirs==4.5.1 playwright==1.57.0 pluggy==1.6.0 pre-commit==3.8.0 prometheus-client==0.19.0 prompt-toolkit==3.0.52 propcache==0.4.1 psutil==7.2.1 psycopg==3.3.2 psycopg-binary==3.3.2 psycopg-pool==3.3.0 psycopg2-binary==2.9.11 pycodestyle==2.11.1 pycparser==3.0 pydantic==2.12.5 pydantic-core==2.41.5 pydantic-settings==2.12.0 pyee==13.0.0 pyflakes==3.1.0 pygments==2.19.2 pyjwt==2.10.1 pyopenssl==25.3.0 pypdf==6.6.2 pytest==7.4.4 pytest-asyncio==0.21.2 pytest-cov==4.1.0
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ pytest-mock==3.15.1 pytest-xdist==3.8.0 python-dateutil==2.9.0.post0 python-docx==1.2.0 python-dotenv==1.2.1 python-iso639==2025.11.16 python-magic==0.4.27 python-multipart==0.0.6 python-oxmsg==0.0.2 pytz==2025.2 pyyaml==6.0.3 rank-bm25==0.2.2 rapidfuzz==3.14.3 redis==5.3.1 referencing==0.37.0 regex==2026.1.15 requests==2.32.5 requests-toolbelt==1.0.0 rich==14.3.1 rpds-py==0.30.0 rtree==1.4.1 scipy==1.17.0 shapely==2.1.2 shellingham==1.5.4 six==1.17.0 sniffio==1.3.1 snowballstemmer==2.2.0 socksio==1.0.0 soupsieve==2.8.3 sqlalchemy==2.0.46 starlette==0.50.0 structlog==23.3.0 tenacity==9.1.2 testcontainers==3.7.1
RUN pip install --no-deps --no-cache-dir --retries 15 --timeout 120 -i https://mirrors.aliyun.com/pypi/simple/ tf-playwright-stealth==1.2.0 tiktoken==0.12.0 tokenizers==0.22.2 tornado==6.5.4 tqdm==4.67.1 trimesh==4.11.1 typer-slim==0.21.1 typing-extensions==4.15.0 typing-inspect==0.9.0 typing-inspection==0.4.2 tzdata==2025.3 tzlocal==5.3.1 unstructured==0.18.27 unstructured-client==0.42.8 urllib3==2.6.3 uuid-utils==0.14.0 uvicorn==0.24.0.post1 uvloop==0.22.1 vine==5.1.0 virtualenv==20.36.1 watchfiles==1.1.1 wcwidth==0.5.0 webencodings==0.5.1 websockets==16.0 wrapt==2.0.1 xxhash==3.6.0 yarl==1.22.0 zipp==3.23.0 zstandard==0.25.0

# FAISS production retrieval deps (see builder stage note)
RUN pip install --no-cache-dir faiss-cpu==1.9.0 scikit-learn==1.5.2 threadpoolctl==3.5.0

# Install Playwright browsers
RUN echo 'SKIP playwright install (offline dev build)'

# Download NLTK data
RUN echo 'SKIP nltk data download (network)' && mkdir -p /app/nltk_data
ENV NLTK_DATA=/app/nltk_data

# Create uploads directory
RUN mkdir -p /app/uploads

# Copy source code (last step for dev)
COPY . .

EXPOSE 8082

CMD ["poetry", "run", "uvicorn", "src.rag_service.main:app", "--host", "0.0.0.0", "--port", "8082", "--reload"]

# =========================
# Stage 5: Production runtime (minimal, uses cached artifacts)
# =========================
FROM python:3.11-slim AS production

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/home/rag \
    XDG_CACHE_HOME=/home/rag/.cache \
    PATH="/app/.venv/bin:$PATH" \
    NLTK_DATA=/app/nltk_data \
    PLAYWRIGHT_BROWSERS_PATH=/home/rag/.cache/ms-playwright

# Install ONLY runtime system dependencies (no build tools)
# Pre-install Playwright browser deps to avoid playwright install-deps
RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources 2>/dev/null || \
    sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list && \
    apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    libmagic1 \
    libreoffice-core \
    # Playwright/Chromium runtime dependencies
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libdbus-1-3 \
    libxkbcommon0 \
    libatspi2.0-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean \
    && rm -rf /var/cache/apt/*

# Create non-root user and directories
RUN groupadd -r rag && useradd -r -g rag rag && \
    mkdir -p /home/rag/.cache /app/uploads /app/logs && \
    chown -R rag:rag /home/rag /app

WORKDIR /app

# Copy virtualenv from builder (cached - only changes when deps change)
COPY --from=builder --chown=rag:rag /app/.venv /app/.venv

# Copy NLTK data from builder (cached)
COPY --from=builder --chown=rag:rag /app/nltk_data /app/nltk_data

# Copy Playwright browsers from playwright-cache stage (cached independently)
COPY --from=playwright-cache --chown=rag:rag /playwright-browsers /home/rag/.cache/ms-playwright

# Copy source code LAST (this changes most frequently)
COPY --chown=rag:rag . .

USER rag

EXPOSE 8082

HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8082/health || exit 1

CMD ["uvicorn", "src.rag_service.main:app", "--host", "0.0.0.0", "--port", "8082", "--workers", "4"]
