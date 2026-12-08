# syntax=docker/dockerfile:1
# Build the static bundle, then copy it into the shared volume that Caddy serves.
FROM node:22.23.5-alpine AS build
WORKDIR /app
RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

FROM node:22.23.5-alpine
COPY --from=build /app/dist /srv
CMD ["sh", "-c", "cp -r /srv/. /out/"]
