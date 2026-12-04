FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir torch==2.2.2 torchvision==0.17.2 \
    --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Compose mounts the DVC workspace at /app without the host Git repository.
RUN dvc config --system core.no_scm true

ENV PYTHONPATH=/app
EXPOSE 8000

CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
