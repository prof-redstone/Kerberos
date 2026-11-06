FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       python3 python3-gssapi krb5-user krb5-pkinit ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 kerberos \
    && useradd --uid 10001 --gid 10001 --system --home-dir /nonexistent --shell /usr/sbin/nologin kerberos

WORKDIR /opt/app
COPY protocol.py server.py client.py ./
CMD ["python3", "-u", "server.py"]
