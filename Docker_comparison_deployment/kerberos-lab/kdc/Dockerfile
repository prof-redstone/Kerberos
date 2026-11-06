FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       krb5-kdc krb5-admin-server krb5-user krb5-pkinit ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY start-kdc.sh /usr/local/bin/start-kdc.sh
RUN chmod 0755 /usr/local/bin/start-kdc.sh
EXPOSE 88/tcp 88/udp 749/tcp 464/tcp 464/udp
CMD ["/usr/local/bin/start-kdc.sh"]
