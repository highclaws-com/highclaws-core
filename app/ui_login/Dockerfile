FROM node:24.22.1-alpine3.24 AS builder

WORKDIR /app

# Copy package.json and install dependencies
COPY package*.json ./
RUN npm ci --no-audit --no-fund

# Provide environment variables to be baked in at build-time by Vite
ARG VITE_CDN_PREFIX

ARG VITE_AUTH_BASE_URL=/auth

ARG VITE_UI_BASE=/

ARG VITE_REDIRECT_URL_ARGKEY=next

ARG VITE_REDIRECT_URL_FALLBACK=/

# Copy source code and build
COPY . .
RUN npm run build

FROM node:24.22.1-alpine3.24

WORKDIR /app

# Install express for production server
COPY package*.json ./
RUN npm ci --omit=dev --no-audit --no-fund

# Copy built artifacts and server script
COPY --from=builder /app/dist ./dist
COPY server.js ./

EXPOSE 8080

CMD ["npm", "start"]
