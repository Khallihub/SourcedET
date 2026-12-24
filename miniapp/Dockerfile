FROM node:22-slim
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Next.js writes this address into the pages, so it is needed at build time.
ARG NEXT_PUBLIC_API_URL=http://localhost:8010
ARG NEXT_PUBLIC_APP_LINK=
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_PUBLIC_APP_LINK=$NEXT_PUBLIC_APP_LINK
RUN npm run build
CMD ["npm", "start"]
