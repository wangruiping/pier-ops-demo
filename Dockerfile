FROM node:22-alpine AS web
WORKDIR /site
COPY ui/package*.json ./
RUN npm ci --no-audit --no-fund --ignore-scripts
COPY ui/index.html ui/style.css ui/main.jsx ./
RUN npm run build && cp index.html dist/
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /site
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY app app
COPY sql sql
COPY tests tests
COPY tools tools
COPY --from=web /site/dist/ public/
USER 65532:65532
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
