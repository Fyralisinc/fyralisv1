FROM ghcr.io/astral-sh/uv:0.12.9@sha256:3f47db7d4a0e00a2323de663864d0b75cb53e5708121f44b8add6d598be667b9 AS uv

FROM python:3.12.14-slim-trixie@sha256:2fe5997d249a808b8eeea52c58a1dbffbba28754dc11699ef5c029f2d818ce79 AS build

ENV UV_LINK_MODE=copy \
    UV_NO_PROGRESS=1 \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /build
COPY --from=uv /uv /usr/local/bin/uv
COPY wheel/requirements.txt /wheel/requirements.txt
COPY wheel/fyralis-*.whl /wheel/
ARG FYRALIS_WHEEL_DIGEST
RUN test "$(sha256sum /wheel/fyralis-*.whl | cut -d ' ' -f 1)" = "${FYRALIS_WHEEL_DIGEST}" \
    && uv venv --python /usr/local/bin/python /opt/fyralis \
    && uv pip install --python /opt/fyralis/bin/python --require-hashes \
        --requirement /wheel/requirements.txt \
    && uv pip install --python /opt/fyralis/bin/python --no-deps /wheel/fyralis-*.whl \
    && uv pip check --python /opt/fyralis/bin/python

FROM python:3.12.14-slim-trixie@sha256:2fe5997d249a808b8eeea52c58a1dbffbba28754dc11699ef5c029f2d818ce79 AS runtime

ARG FYRALIS_VERSION
ARG FYRALIS_SOURCE_REVISION
ARG FYRALIS_WHEEL_DIGEST
LABEL org.opencontainers.image.title="Fyralis" \
      org.opencontainers.image.source="https://github.com/Fyralisinc/fyralisv1" \
      org.opencontainers.image.version="${FYRALIS_VERSION}" \
      org.opencontainers.image.revision="${FYRALIS_SOURCE_REVISION}" \
      org.fyralis.wheel.digest="${FYRALIS_WHEEL_DIGEST}"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/fyralis/bin:${PATH}"
COPY --from=build /opt/fyralis /opt/fyralis
RUN test -n "${FYRALIS_VERSION}" \
    && test -n "${FYRALIS_SOURCE_REVISION}" \
    && test -n "${FYRALIS_WHEEL_DIGEST}" \
    && /opt/fyralis/bin/python -I -c "import fyralis" \
    && test "$(fyralis version)" = "${FYRALIS_VERSION}" \
    && fyralis migrations inspect >/dev/null
WORKDIR /app
USER 65532:65532
CMD ["fyralis", "version"]
