FROM --platform=linux/amd64 debian@sha256:99c0b25c46d0214d5a2091092e7908907dcaecd6a962cde0ac700acee222b6f3 AS build

LABEL org.opencontainers.image.source="https://github.com/tdlib/td"
LABEL org.opencontainers.image.revision="4c6377aa7386c39217878a9a56d581922ad37ca4"
LABEL org.opencontainers.image.licenses="BSL-1.0"

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        ca-certificates=20250419~deb12u2 \
        cmake=3.25.1-1 \
        curl=7.88.1-10+deb12u15 \
        g++=4:12.2.0-3 \
        gperf=3.1-1 \
        libssl-dev=3.0.22-1~deb12u2 \
        make=4.3-4.1 \
        zlib1g-dev=1:1.2.13.dfsg-1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
RUN curl --fail --location --silent --show-error \
        "https://github.com/tdlib/td/archive/4c6377aa7386c39217878a9a56d581922ad37ca4.tar.gz" \
        --output tdlib.tar.gz \
    && echo "472015605fffa826bfba6ccf7d888905b436ecce94c8a6826203792edfbe5731  tdlib.tar.gz" \
        | sha256sum --check --strict \
    && mkdir source \
    && tar --extract --gzip --file tdlib.tar.gz --directory source --strip-components=1

RUN cmake -S source -B build \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DTD_ENABLE_JNI=OFF \
    && cmake --build build --target tdjson --parallel 2 \
    && install -D -m 0755 build/libtdjson.so /artifact/lib/libtdjson.so \
    && install -D -m 0644 source/LICENSE_1_0.txt /artifact/licenses/tdlib/LICENSE_1_0.txt

FROM build AS qualified
RUN mkdir -p /artifact/manifest \
    && dpkg-query --show --showformat='${binary:Package}\t${Version}\n' \
        | LC_ALL=C sort > /artifact/manifest/build-packages-linux-amd64.txt

FROM scratch AS artifact
COPY --from=qualified /artifact/ /
