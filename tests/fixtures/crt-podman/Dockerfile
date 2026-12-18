FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends coreutils \
    && rm -rf /var/lib/apt/lists/*
COPY cal-verify /usr/local/bin/cal-verify
RUN chmod 0555 /usr/local/bin/cal-verify
USER 65532:65532
ENTRYPOINT ["/usr/local/bin/cal-verify"]
