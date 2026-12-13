FROM python:3.12-slim AS backend
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-writer python3-uno tesseract-ocr tesseract-ocr-ind tesseract-ocr-eng fontconfig && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir '.[pipeline]'
ENV REPORT_DATA_DIR=/data UNO_PYTHON=/usr/bin/python3 LIBREOFFICE_BIN=/usr/bin/soffice
CMD ["uvicorn", "academic_report.pipeline.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]

FROM backend AS runner
USER root
RUN apt-get update && apt-get install -y --no-install-recommends docker.io && rm -rf /var/lib/apt/lists/*
CMD ["uvicorn", "academic_report.pipeline.runner_api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8090"]
