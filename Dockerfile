FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci
COPY web/ .
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# The base build remains small. Do not bake model snapshots or Mac venvs into images.
ARG LOCAL_AI=0
RUN if [ "$LOCAL_AI" = 1 ]; then \
    python -m venv /opt/cpu && \
    /opt/cpu/bin/pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.9.1 && \
    /opt/cpu/bin/pip install --no-cache-dir 'gliner2[local]==2.2.2' sentence-transformers==5.4.1 transformers==5.27.1; fi
ARG MOBILE_OCR=0
COPY requirements-ocr.txt .
RUN if [ "$MOBILE_OCR" = 1 ]; then \
    apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/* && \
    python -m venv .venv-ocr && .venv-ocr/bin/pip install --no-cache-dir -r requirements-ocr.txt; fi
COPY . .
COPY --from=ui /ui/dist web/dist
CMD ["python","-m","uvicorn","app:app","--no-access-log","--host","0.0.0.0","--port","8000"]
