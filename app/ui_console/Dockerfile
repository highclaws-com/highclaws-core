FROM node:24.22.1-alpine3.24 AS builder

WORKDIR /app

# Copy package.json and install dependencies
COPY package*.json ./
RUN npm ci --no-audit --no-fund

ARG VITE_CDN_PREFIX
ARG VITE_UI_BASE=/
ARG VITE_PROVISION_API_PREFIX
ARG VITE_CONNECTORS_API_PREFIX
ARG VITE_BILLING_API_PREFIX
ARG VITE_TUTORIAL_BASE_URL
ARG VITE_UI_LAYOUT_DEBUG
ARG VITE_MAX_RIDS_PER_RELOAD
ARG VITE_MAX_SANDBOX_AGENTS

# Copy source code and build
COPY . .
RUN npm run build

FROM node:24.22.1-alpine3.24

WORKDIR /app

# Copy node_modules from builder instead of re-installing
COPY package*.json ./
COPY --from=builder /app/node_modules ./node_modules

# Copy built artifacts and server script
COPY --from=builder /app/dist ./dist
COPY server.js ./

EXPOSE 8080

CMD ["npm", "start"]
