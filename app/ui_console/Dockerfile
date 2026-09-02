FROM node:20-alpine AS builder

WORKDIR /app

# Copy package.json and install dependencies
COPY package*.json ./
RUN npm install

ARG VITE_CDN_PREFIX
ARG VITE_UI_BASE=/
ARG VITE_PROVISION_API_PREFIX
ARG VITE_CONNECTORS_API_PREFIX
ARG VITE_BILLING_API_PREFIX
ARG VITE_UI_LAYOUT_DEBUG
ARG VITE_MAX_RIDS_PER_RELOAD
ARG VITE_MAX_CREW_AGENTS

# Copy source code and build
COPY . .
RUN npm run build

FROM node:20-alpine

WORKDIR /app

# Install express for production server
COPY package*.json ./
RUN npm install --omit=dev

# Copy built artifacts and server script
COPY --from=builder /app/dist ./dist
COPY server.js ./

EXPOSE 8080

CMD ["npm", "start"]
