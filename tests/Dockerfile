FROM node:22-alpine
RUN apk add --no-cache chromium font-noto-cjk
ENV PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
WORKDIR /tests
COPY package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY screen.mjs ./
USER node
CMD ["node","screen.mjs"]
