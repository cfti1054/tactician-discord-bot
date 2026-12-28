FROM node:24-alpine AS sdk
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --include=dev --ignore-scripts
COPY activity.js ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY server.py ./
COPY static/ static/
COPY --from=sdk /build/static/discord-activity.js static/
CMD ["python", "server.py"]
