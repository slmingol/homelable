# The browser runs here, not on the host. Keep the tag equal to @playwright/test.
FROM mcr.microsoft.com/playwright:v1.66.1-noble
WORKDIR /e2e
COPY package.json package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY . .
ENTRYPOINT ["npx", "playwright", "test"]
