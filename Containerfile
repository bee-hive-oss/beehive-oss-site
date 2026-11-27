FROM docker.io/library/debian:trixie-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 nodejs \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/sh --user-group bee

USER bee
WORKDIR /work
