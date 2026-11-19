FROM node:24.22.1-alpine3.24 AS builder

WORKDIR /app

COPY package*.json ./
RUN npm ci --no-audit --no-fund

COPY . .
ARG VITE_LANDING_NAME
ARG VITE_CDN_PREFIX
ARG VITE_LEGAL_BASE_URL
ARG VITE_SUPPORT_EMAIL
ARG VITE_COOKIE_DOMAIN
ARG VITE_CLI_REPO_URL
ARG VITE_MODEL_TOKENS_MONTHLY_USD
ARG VITE_MAX_COMPUTE_UNITS
RUN npm run build

FROM node:24.22.1-alpine3.24

WORKDIR /app

COPY package*.json ./
RUN npm ci --omit=dev --no-audit --no-fund

COPY --from=builder /app/dist ./dist
COPY server.js ./

EXPOSE 8080

CMD ["npm", "start"]
