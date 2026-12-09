# The Next.js frontend. Build: docker build -f frontend/Dockerfile frontend
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# NEXT_PUBLIC_* values go into the browser bundle at build time.
# An empty API URL makes the browser call /api/v1 on the same host (Nginx sends it to FastAPI).
ARG NEXT_PUBLIC_API_URL=""
ARG NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL \
    NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=$NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY \
    NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in \
    NEXT_PUBLIC_CLERK_SIGN_UP_URL=/sign-up \
    NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:24-alpine
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN adduser -D -u 10001 neev
COPY --from=build --chown=neev /app/.next/standalone ./
COPY --from=build --chown=neev /app/.next/static ./.next/static
COPY --from=build --chown=neev /app/public ./public
USER neev
EXPOSE 3000
CMD ["node", "server.js"]
