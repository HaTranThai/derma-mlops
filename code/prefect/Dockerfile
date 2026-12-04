FROM prefecthq/prefect:2-python3.11

RUN pip install --no-cache-dir "psycopg[binary,pool]==3.1.19" mlflow-skinny==2.11.3 numpy==1.26.4 pillow==10.3.0 minio==7.2.7 "dvc[s3]>=3.0,<4"
RUN pip install --no-cache-dir torch==2.2.2 torchvision==0.17.2 --index-url https://download.pytorch.org/whl/cpu

COPY backend/app /app/app
COPY prefect/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && dvc config --system core.no_scm true

ENV PYTHONPATH=/app
WORKDIR /app

CMD ["/entrypoint.sh"]
