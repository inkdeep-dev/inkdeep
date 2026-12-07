# syntax=docker/dockerfile:1

FROM node:25-alpine AS builder

RUN npm install --global pnpm@11.29.0

WORKDIR /app

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY web/package.json ./web/package.json

RUN pnpm install --frozen-lockfile

COPY web ./web

RUN pnpm --dir web build

FROM nginx:1.31-alpine AS runtime

COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY web/docker-entrypoint.d/40-inkdeep-resolver.sh /docker-entrypoint.d/40-inkdeep-resolver.sh
RUN chmod +x /docker-entrypoint.d/40-inkdeep-resolver.sh
COPY --from=builder /app/web/dist /usr/share/nginx/html

EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/"]
