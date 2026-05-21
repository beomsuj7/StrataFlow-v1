# ============================================================================
# Multi-stage Dockerfile for Next.js 14 Frontend
# Optimized for production: minimal Alpine image, standalone output
# ============================================================================

# -----------------------------------------------------------------------------
# Stage 1: Dependencies - Install dependencies separately for better caching
# -----------------------------------------------------------------------------
FROM node:20-alpine AS deps

WORKDIR /app

# Install dependencies for native modules (if needed)
RUN apk add --no-cache libc6-compat

# Copy package files
COPY package*.json ./

# Install dependencies (production + dev for build)
RUN npm ci --legacy-peer-deps || npm install --legacy-peer-deps

# -----------------------------------------------------------------------------
# Stage 2: Builder - Build Next.js application
# -----------------------------------------------------------------------------
FROM node:20-alpine AS builder

WORKDIR /app

# Copy dependencies from deps stage
COPY --from=deps /app/node_modules ./node_modules

# Copy application code
COPY . .

# Disable telemetry during build
ENV NEXT_TELEMETRY_DISABLED=1

# Set internal API URL for Next.js rewrites (Docker network)
ARG INTERNAL_API_URL=http://backend:8000
ENV INTERNAL_API_URL=${INTERNAL_API_URL}

# NEXT_PUBLIC_* vars must be available at build time for Next.js to embed them
ARG NEXT_PUBLIC_API_URL=http://localhost:28001
ARG NEXT_PUBLIC_WS_URL=ws://localhost:28001
ARG NEXT_PUBLIC_CRAWLER_URL=http://localhost:28002
ARG NEXT_PUBLIC_BOT_URL=http://localhost:28003
ARG NEXT_PUBLIC_ADMIN_API_KEY=
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
ENV NEXT_PUBLIC_WS_URL=${NEXT_PUBLIC_WS_URL}
ENV NEXT_PUBLIC_CRAWLER_URL=${NEXT_PUBLIC_CRAWLER_URL}
ENV NEXT_PUBLIC_BOT_URL=${NEXT_PUBLIC_BOT_URL}
ENV NEXT_PUBLIC_ADMIN_API_KEY=${NEXT_PUBLIC_ADMIN_API_KEY}

# Build Next.js app (generates standalone output)
RUN npm run build

# -----------------------------------------------------------------------------
# Stage 3: Runner - Minimal production image
# -----------------------------------------------------------------------------
FROM node:20-alpine AS runtime

# Create non-root user for security
RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs

WORKDIR /app

# Set production environment
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
# Next.js standalone must bind to 0.0.0.0 inside Docker (not 127.0.0.1)
ENV HOSTNAME="0.0.0.0"
ENV PORT=3000

# Copy necessary files from builder
# Next.js standalone output includes only necessary files
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

# Set proper permissions
RUN chown -R nextjs:nodejs /app

# Switch to non-root user
USER nextjs

# Expose port
EXPOSE 3000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost:3000/ || exit 1

# Start Next.js in production mode
CMD ["node", "server.js"]
