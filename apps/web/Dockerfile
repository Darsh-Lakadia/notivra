# Build from the repository root: docker build -f apps/web/Dockerfile .
FROM node:24-trixie-slim AS base
ENV NEXT_TELEMETRY_DISABLED=1

FROM base AS deps
RUN npm install --global pnpm@11.9.0
WORKDIR /srv
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY patches patches
COPY apps/web/package.json apps/web/
# The root "prepare" script installs git hooks, which an image has no use for.
RUN --mount=type=cache,target=/pnpm/store \
    pnpm install --frozen-lockfile --ignore-scripts --filter @app/web --store-dir /pnpm/store

FROM deps AS source
WORKDIR /srv/apps/web
COPY apps/web .

# Compose syncs source changes into this stage, so the user must be able to write to it.
FROM source AS dev
RUN chown -R node:node /srv/apps/web
USER node
EXPOSE 3000
CMD ["node_modules/.bin/next", "dev"]

FROM source AS build
# Public values are compiled into the JavaScript bundle.
ARG NEXT_PUBLIC_APP_NAME=App
RUN node_modules/.bin/next build

FROM base AS prod
WORKDIR /srv
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node:node /srv/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /srv/apps/web/.next/static apps/web/.next/static
USER node
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
