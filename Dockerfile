FROM ubuntu:24.04

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    bash build-essential ca-certificates curl git jq openssh-client ripgrep xdg-utils \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL --retry 3 https://downloads.factory.ai/factory-cli/releases/1.39.0/linux/arm64/droid \
        -o /usr/local/bin/droid \
    && echo '013c4537dfb2c36b7900498ffb945ec699bf69ddceda2be4b99db033ec95f62b  /usr/local/bin/droid' | sha256sum -c - \
    && chmod 755 /usr/local/bin/droid \
    && install -d -m 700 -o ubuntu -g ubuntu /home/ubuntu/.factory \
    && ln -s /home/ubuntu /shared

RUN mkdir -p /opt/droid && mv /usr/local/bin/droid /opt/droid/droid
COPY --chmod=755 sandbox-droid /usr/local/bin/droid
COPY --chmod=755 container-setup /usr/local/bin/container-setup
COPY sandbox-instructions.md /usr/local/share/sandbox-instructions.md
USER ubuntu:ubuntu
ENV HOME=/home/ubuntu
WORKDIR /home/ubuntu
RUN test -r /usr/local/share/sandbox-instructions.md && test "$(/opt/droid/droid --version)" = "1.39.0"

CMD ["container-setup", "--daemon"]
