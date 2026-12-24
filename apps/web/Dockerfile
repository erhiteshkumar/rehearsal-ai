FROM node:22-bookworm-slim AS build
WORKDIR /srv
COPY package*.json ./
COPY apps/web/package.json apps/web/
RUN npm ci
COPY apps/web apps/web
COPY scenarios scenarios
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build && npm prune --omit=dev

FROM node:22-bookworm-slim
WORKDIR /srv
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 API_INTERNAL_URL=http://api:8000
COPY --from=build /srv/node_modules node_modules
COPY --from=build --chown=node:node /srv/apps/web apps/web
USER node
WORKDIR /srv/apps/web
CMD ["node", "../../node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0"]
