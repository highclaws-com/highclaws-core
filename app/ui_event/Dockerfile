FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm install

ARG UI_BASE=/scheduled
ENV VITE_UI_BASE=$UI_BASE

ARG UI_LAYOUT_DEBUG=false
ENV VITE_UI_LAYOUT_DEBUG=$UI_LAYOUT_DEBUG

ARG API_BASE=/scheduled-api
ENV VITE_API_BASE=$API_BASE

COPY . .
RUN npm run build

FROM node:20-alpine

WORKDIR /app

COPY package*.json ./
RUN npm install --omit=dev

COPY --from=builder /app/dist ./dist
COPY server.js ./

EXPOSE 8080

CMD ["npm", "start"]
