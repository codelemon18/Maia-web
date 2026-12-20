# syntax=docker/dockerfile:1
#
# Maia-2 분석 웹 서비스 이미지. 가중치는 이미지에 넣지 않는다(/models 볼륨 또는 첫 실행 시 다운로드).
#
#   실제 추론(CPU torch):  docker build -t maia-web .
#   목 전용(가볍게):       docker build -t maia-web:mock --build-arg INSTALL_MODEL=0 --build-arg DEFAULT_BACKEND=mock .
#
# 내부망 전용이다. 컨테이너는 0.0.0.0:8080 에서 듣지만, 호스트에 게시할 때는 반드시 내부 인터페이스로 제한할 것.

FROM python:3.12-slim AS builder
ARG INSTALL_MODEL=1
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /build
COPY requirements.txt requirements-model.txt ./
RUN pip install -r requirements.txt
RUN if [ "$INSTALL_MODEL" = "1" ]; then \
      pip install 'torch>=2.8.0,<2.9' --index-url https://download.pytorch.org/whl/cpu \
      && pip install -r requirements-model.txt; \
    fi
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-deps .

FROM python:3.12-slim
ARG DEFAULT_BACKEND=maia2
LABEL org.opencontainers.image.title="maia-web" \
      org.opencontainers.image.description="Maia-2 analysis web service (internal network only)" \
      org.opencontainers.image.licenses="AGPL-3.0-only" \
      org.opencontainers.image.source="https://github.com/codelemon18/maia-web"
COPY --from=builder /opt/venv /opt/venv
COPY LICENSE /usr/share/doc/maia-web/LICENSE
RUN useradd --system --uid 10001 --create-home maia \
    && mkdir /models && chown maia:maia /models
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    MAIA_BACKEND=${DEFAULT_BACKEND} \
    MAIA_HOST=0.0.0.0 \
    MAIA_PORT=8080 \
    MAIA_CACHE_DIR=/models
VOLUME /models
USER maia
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
  CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('MAIA_PORT','8080'), timeout=4)"
CMD ["python", "-m", "maia_web"]
