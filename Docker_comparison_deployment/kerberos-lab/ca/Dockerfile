FROM debian:bookworm-slim
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends openssl ca-certificates bash \
    && rm -rf /var/lib/apt/lists/*
COPY init-ca.sh issue-certs.sh extensions.tls extensions.kdc extensions.client /scripts/
RUN chmod 0755 /scripts/*.sh
WORKDIR /work
CMD ["bash"]
