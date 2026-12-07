FROM ghcr.io/astral-sh/uv:0.12.9@sha256:3f47db7d4a0e00a2323de663864d0b75cb53e5708121f44b8add6d598be667b9 AS uv

FROM mcr.microsoft.com/azurelinux/base/python:3.12.16-2-azl3.0.20261116-amd64@sha256:245cd38601c1eac71b237e00b4496afc85680fdd0c52e1c4106625ffac116cc0 AS build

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
    && uv pip install --python /opt/fyralis/bin/python --no-index --no-deps \
        /opt/fyralis/lib/python3.12/site-packages/fyralis/gateway_plugins/*.whl \
    && uv pip check --python /opt/fyralis/bin/python
COPY code-model /opt/fyralis/models/jina-code

FROM mcr.microsoft.com/azurelinux/distroless/python:3.12.16-2-nonroot-azl3.0.20261116-amd64@sha256:6a847630f7d541c17fc4ce21a0dceffe3766167ddb6e0117fbd18eee0eb4d616 AS runtime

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
