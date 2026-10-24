FROM node:24.22.1-alpine3.24 AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY . .

ARG VITE_CDN_PREFIX
ARG VITE_REDIRECT_URL="/"
ARG VITE_REDIRECT_TIMEOUT="10"

RUN npm run build

FROM node:24.22.1-alpine3.24
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev --no-audit --no-fund && npm cache clean --force
COPY --from=build /app/dist ./dist
COPY server.js .

EXPOSE 8080
CMD ["npm", "start"]
