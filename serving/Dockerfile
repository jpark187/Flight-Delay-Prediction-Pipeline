FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py features.py model.json ./
# Cloud Run sets $PORT; one worker per container, Cloud Run scales containers
CMD exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1
