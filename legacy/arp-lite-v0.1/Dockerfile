FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    ARP_REPO_ROOT=/app \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 依赖与代码分离，便于缓存
COPY pyproject.toml README.md ./
COPY src ./src
COPY modules ./modules
COPY configs ./configs
COPY examples ./examples

RUN pip install --no-cache-dir . \
    && pip install --no-cache-dir "pytest>=8" "pytest-asyncio>=0.23"

# 非 root 运行；data 作为唯一可写目录
RUN useradd -m -u 1000 arp \
    && mkdir -p /app/data/artifacts /app/data/state /app/data/logs \
    && chown -R arp:arp /app

USER arp
VOLUME ["/app/data"]

ENTRYPOINT ["arp-lite"]
CMD ["doctor"]
