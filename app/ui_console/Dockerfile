FROM node:20-alpine AS builder

WORKDIR /app

# Copy package.json and install dependencies
COPY package*.json ./
RUN npm install

ARG UI_BASE=/
ENV VITE_UI_BASE=$UI_BASE
ARG PROVISION_API_PREFIX
ENV VITE_PROVISION_API_PREFIX=$PROVISION_API_PREFIX
ARG CONNECTORS_API_PREFIX
ENV VITE_CONNECTORS_API_PREFIX=$CONNECTORS_API_PREFIX
ARG UI_LAYOUT_DEBUG
ENV VITE_UI_LAYOUT_DEBUG=$UI_LAYOUT_DEBUG
ARG MAX_RIDS_PER_RELOAD
ENV VITE_MAX_RIDS_PER_RELOAD=$MAX_RIDS_PER_RELOAD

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
