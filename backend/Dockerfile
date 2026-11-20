FROM python:3.11-slim
# WITH_ML=1 installs torch/sentence-transformers/faiss (large, enables dense + hybrid with embeddings)
ARG WITH_ML=0
WORKDIR /app
COPY requirements.txt requirements-ml.txt ./
RUN if [ "$WITH_ML" = "1" ]; then pip install --no-cache-dir -r requirements-ml.txt; \
    else pip install --no-cache-dir -r requirements.txt; fi
COPY backend/ ./backend/
ENV PYTHONPATH=/app/backend INDICRAG_ROOT=/app INDICRAG_DATA=/app/data
EXPOSE 8000
CMD ["uvicorn", "indicrag.api:app", "--host", "0.0.0.0", "--port", "8000"]
