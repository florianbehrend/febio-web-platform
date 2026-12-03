# syntax=docker/dockerfile:1
# FEBio web platform frontend (REQ-FE-016). Build: docker build -t febio-frontend .

# --- Build stage ---------------------------------------------------------------
FROM node:26.14.0-alpine3.24 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# --- Runtime stage: unprivileged nginx (stable line) on port 8080 ------------
FROM nginxinc/nginx-unprivileged:1.30.6-alpine3.24
# nginx.conf is a template: the image's entrypoint substitutes the variables below at start (ADR-009).
ENV API_UPSTREAM=http://api:8000
# Caddy's fixed address on the staging VM: the only sender whose X-Forwarded-For nginx
# accepts (spec 005 research R3).
ENV TRUSTED_PROXY_ADDRESS=10.231.250.11
# Largest request body on /api/: the backend's MAX_UPLOAD_BYTES plus the multipart envelope.
ENV NGINX_MAX_BODY_SIZE=55m
# Fills ${NGINX_LOCAL_RESOLVERS} in the template from /etc/resolv.conf.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /app/dist/frontend/browser /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1:8080/ >/dev/null || exit 1
