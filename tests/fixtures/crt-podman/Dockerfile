FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends coreutils \
    && rm -rf /var/lib/apt/lists/*
COPY cal-verify/rust/target/release/cal-verify /usr/local/bin/cal-verify
RUN test -f /usr/local/bin/cal-verify && test -x /usr/local/bin/cal-verify && chmod 0555 /usr/local/bin/cal-verify
USER 65532:65532
ENTRYPOINT ["/usr/local/bin/cal-verify"]
