# syntax=docker/dockerfile:1
# Contexto: raíz del repositorio. Dockerfile.dockerignore incluye empleo/ y compartido/.
# docker build -f empleo/Dockerfile .
FROM node:24-alpine AS build
WORKDIR /app/empleo
COPY empleo/package.json empleo/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY compartido/ /app/compartido/
COPY empleo/ ./
RUN npm run build
FROM caddy:2
COPY --from=build /app/empleo/dist /srv
# Montar el Caddyfile de producción; no conectar a producción desde este cambio.
