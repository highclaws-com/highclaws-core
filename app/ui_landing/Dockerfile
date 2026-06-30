FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm install

COPY . .
ARG VITE_PLAN_ID_FREE_TRIAL
ARG VITE_PLAN_ID_STANDARD
ARG VITE_PLAN_ID_ONE_MONTH_TRIAL
ARG VITE_PLAN_ID_YEARLY
ARG VITE_STRIPE_PUBLISHABLE_KEY
RUN npm run build

FROM node:20-alpine

WORKDIR /app

COPY package*.json ./
RUN npm install --omit=dev

COPY --from=builder /app/dist ./dist
COPY server.js ./

EXPOSE 8080

CMD ["npm", "start"]
