FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm install

ARG UI_BASE=/file-browser
ENV VITE_UI_BASE=$UI_BASE

ARG BACKEND_URL=/file-api
ENV VITE_BACKEND_URL=$BACKEND_URL

ARG SEARCH_API_URL=/search-api/api/v1
ENV VITE_SEARCH_API_URL=$SEARCH_API_URL

ARG WOPI_TOKEN=dummy_wopi_token
ENV VITE_WOPI_TOKEN=$WOPI_TOKEN

ARG UI_LAYOUT_DEBUG=false
ENV VITE_UI_LAYOUT_DEBUG=$UI_LAYOUT_DEBUG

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
