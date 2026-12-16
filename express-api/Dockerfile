FROM node:24-bookworm-slim AS build
WORKDIR /app
COPY package*.json ./
RUN --mount=type=secret,id=ca,target=/tmp/ca.pem if [ -f /tmp/ca.pem ]; then export NODE_EXTRA_CA_CERTS=/tmp/ca.pem; fi; npm ci --no-audit --no-fund --ignore-scripts
COPY tsconfig.json .
COPY src src
RUN npm run build && npm prune --omit=dev --offline --ignore-scripts --no-audit --no-fund
FROM node:24-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build --chown=node:node /app/node_modules node_modules
COPY --from=build --chown=node:node /app/dist dist
USER node
EXPOSE 8000
CMD ["node","dist/app.js"]
