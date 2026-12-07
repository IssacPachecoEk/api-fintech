FROM node:24.14.1-alpine

ENV NODE_ENV=production \
    PORT=3001
WORKDIR /app

COPY --chown=node:node package.json server.js ./
USER node
EXPOSE 3001
CMD ["node", "server.js"]
