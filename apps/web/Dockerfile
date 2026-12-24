# syntax=docker/dockerfile:1

FROM node:24-slim AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig.json vite.config.ts index.html ./
COPY src ./src
COPY public ./public
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.31-alpine AS runtime
COPY --chmod=0644 nginx.conf /etc/nginx/conf.d/default.conf
COPY --chmod=0644 security-headers.conf /etc/nginx/security-headers.conf
COPY --chmod=a=rX,u+w --from=builder /app/dist /usr/share/nginx/html
EXPOSE 8080
