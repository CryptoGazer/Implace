# Implace web app (Next.js) for the demo server. Build context: the repository root.
FROM node:22-slim AS build
# pnpm pinned to package.json "packageManager", installed with npm: the corepack of some Node
# images cannot start pnpm 12 (it ships pnpm.mjs), seen on a Mac 05.12.
RUN npm install -g pnpm@12.26.0
WORKDIR /web
COPY apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY apps/web/ ./
# The API's address is built into the page: the same origin, Caddy sends /api/* to the API.
ARG NEXT_PUBLIC_API_BASE_URL=https://implace.xyz
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

FROM node:22-slim
WORKDIR /web
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node:node /web ./
USER node
EXPOSE 3000
CMD ["node_modules/.bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
