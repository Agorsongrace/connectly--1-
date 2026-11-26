# Connectly — Single-container build: Node 22 + Python 3 + Vite frontend
# Runs server.ts (Express/WS gateway) which auto-spawns tcp_server/server.py

FROM node:22-slim

# Install Python 3 for the dedicated TCP server
RUN apt-get update && \
    apt-get install -y --no-install-recommends python3 python3-pip python3-venv && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

# Install Node dependencies
COPY package.json ./
RUN npm install --legacy-peer-deps

# Copy application source
COPY index.html tsconfig.json vite.config.ts ./
COPY src/ ./src/
COPY server.ts ./
COPY backend/ ./backend/
COPY tcp_server/ ./tcp_server/
COPY database/ ./database/
COPY deployment/ ./deployment/

# Build the Vite frontend into dist/
RUN npm run build

# Create persistent data directories
RUN mkdir -p /app/data /app/uploads

ENV NODE_ENV=production
ENV TCP_HOST=127.0.0.1
ENV TCP_PORT=9000

EXPOSE 3000

# server.ts spawns tcp_server/server.py and serves the app on PORT
CMD ["node", "--experimental-sqlite", "--import", "tsx", "server.ts"]
