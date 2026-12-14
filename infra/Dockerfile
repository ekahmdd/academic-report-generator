FROM python:3.12-slim AS backend
RUN printf 'Acquire::ForceIPv4 "true";\nAcquire::Retries "3";\nAcquire::http::Timeout "30";\n' > /etc/apt/apt.conf.d/99-network
COPY infra/fetch-debs.py /usr/local/bin/fetch-debs.py
RUN apt-get update
RUN python /usr/local/bin/fetch-debs.py libreoffice-writer python3-uno tesseract-ocr tesseract-ocr-ind tesseract-ocr-eng fontconfig && apt-get install -y --no-install-recommends libreoffice-writer python3-uno tesseract-ocr tesseract-ocr-ind tesseract-ocr-eng fontconfig
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir '.[pipeline]'
ENV REPORT_DATA_DIR=/data UNO_PYTHON=/usr/bin/python3 LIBREOFFICE_BIN=/usr/bin/soffice
CMD ["uvicorn", "academic_report.pipeline.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]

FROM backend AS runner
USER root
RUN python /usr/local/bin/fetch-debs.py docker-cli && apt-get install -y --no-install-recommends docker-cli && docker --version && rm -rf /var/lib/apt/lists/*
CMD ["uvicorn", "academic_report.pipeline.runner_api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8090"]
