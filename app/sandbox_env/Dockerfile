FROM node:25.9-trixie

# Install system dependencies: git, curl, ping, and build tools
RUN apt-get update && apt-get install -y \
    git \
    curl \
    iputils-ping \
    build-essential \
    python3 \
    pkg-config \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Rust
ENV PATH="/root/.cargo/bin:${PATH}"
RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y

# Install pnpm
ENV PNPM_HOME="/root/.local/share/pnpm"
ENV PATH="${PNPM_HOME}:${PATH}"
RUN npm install -g pnpm && SHELL=bash pnpm setup

# Clone and build the agent-browser cli with a tab-isolation feature
WORKDIR /agent-browser
RUN git clone --depth 1 -b feat-tab-isolation https://github.com/w32zhong/agent-browser.git . \
    && pnpm install \
    && pnpm build:native \
    && pnpm link --global \
    && rm -rf .git src

WORKDIR /home/node
