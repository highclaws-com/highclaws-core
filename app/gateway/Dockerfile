FROM smallstep/step-cli:latest AS step-cli
FROM apache/apisix:3.15.0-debian
COPY --from=step-cli /usr/local/bin/step /usr/local/bin/step

USER root

# bootstrap tools
RUN apt-get update && apt-get install -y \
    curl jq \
    && rm -rf /var/lib/apt/lists/*

# to hold step-cli bootstrap files:
RUN mkdir /home/apisix && chown -R apisix:apisix /home/apisix

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

USER apisix
CMD ["tail", "-f", "/dev/null"]
