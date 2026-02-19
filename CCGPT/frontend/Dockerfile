# Multi-stage Dockerfile for CustomerCareGPT Frontend
# Build: docker build --target production -t frontend .
# Run: docker run -p 80:80 -e VITE_API_URL=https://api.example.com frontend (build-time env; set at build)

FROM node:18-alpine AS builder

WORKDIR /app

# Install all deps (including devDependencies for build)
COPY package*.json ./
RUN npm ci

# Build with production env; API URL from build arg
ARG VITE_API_URL=
ENV VITE_API_URL=$VITE_API_URL
COPY . .
RUN npm run build

# Production stage: only nginx + built assets (no Node, minimal image)
FROM nginx:alpine AS production

COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf

EXPOSE 80

# Healthcheck against local container (wget is in alpine)
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://127.0.0.1:80/ || exit 1

CMD ["nginx", "-g", "daemon off;"]