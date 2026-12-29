FROM node:24-alpine AS assets
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --include=dev --ignore-scripts
COPY activity.js build.mjs ./
COPY harbor/ harbor/
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY server.py ./
COPY static/ static/
COPY --from=assets /build/static/ static/
CMD ["python", "server.py"]
