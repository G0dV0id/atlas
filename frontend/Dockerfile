# Atlas frontend — production image.
#
# Multi-stage build: stage 1 compiles the React app with Node (dev
# dependencies included), stage 2 copies ONLY the compiled static
# output into a minimal nginx image. This keeps the final image small
# (no Node runtime, no node_modules) and is the standard pattern for
# shipping a Vite/React SPA in production — verified by actually
# running `npm run build` against this exact source during development
# of this package (see README "What was actually tested").

# ---- Stage 1: build ----
FROM node:20-slim AS build

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm install

COPY . .

# VITE_API_BASE_URL is baked into the static JS bundle at BUILD time
# (Vite inlines import.meta.env.* at build time, it is NOT read at
# container startup) — so it must be passed as a build arg, not a
# runtime environment variable. See docker-compose.yml for how this is
# wired, and the README for why this matters if you deploy the frontend
# and backend on different hosts.
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL

RUN npm run build

# ---- Stage 2: serve ----
FROM nginx:1.27-alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
