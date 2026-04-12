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
RUN npm install -g pnpm

# Clone and build the agent-browser cli with a tab-isolation feature
WORKDIR /agent-browser
RUN git clone --depth 1 -b feat-tab-isolation https://github.com/w32zhong/agent-browser.git . \
    && pnpm install \
    && pnpm build \
    && pnpm build:native \
    && pnpm link --global \
    && rm -rf .git src
