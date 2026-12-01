FROM ghcr.io/astral-sh/uv:0.12.9@sha256:3f47db7d4a0e00a2323de663864d0b75cb53e5708121f44b8add6d598be667b9 AS uv

FROM mcr.microsoft.com/azurelinux/base/python:3.12.14-1-azl3.0.20260825-amd64@sha256:e78d836b08c26a523812686ca426c019a190d1d5c764aadf9e9fafffde5c72e9 AS build

ENV UV_LINK_MODE=copy \
    UV_NO_PROGRESS=1 \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /build
COPY --from=uv /uv /usr/local/bin/uv
COPY wheel/requirements.txt /wheel/requirements.txt
COPY wheel/fyralis-*.whl /wheel/
ARG FYRALIS_WHEEL_DIGEST
RUN test "$(sha256sum /wheel/fyralis-*.whl | cut -d ' ' -f 1)" = "${FYRALIS_WHEEL_DIGEST}" \
    && uv venv --python /usr/bin/python3 /opt/fyralis \
    && uv pip install --python /opt/fyralis/bin/python --require-hashes \
        --requirement /wheel/requirements.txt \
    && uv pip install --python /opt/fyralis/bin/python --no-deps /wheel/fyralis-*.whl \
    && uv pip check --python /opt/fyralis/bin/python

FROM mcr.microsoft.com/azurelinux/distroless/python:3.12.14-1-nonroot-azl3.0.20260825-amd64@sha256:62e947ec7edfe308b97cebfab4e89e413c66a63ffcb3c021cb25ff3b70332639 AS runtime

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
WORKDIR /app
USER 65532:65532
CMD ["fyralis", "version"]
