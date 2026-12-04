import hashlib
import io
import json
import logging

from minio import Minio
from minio.error import S3Error

from app.core.config import settings

logger = logging.getLogger("model_store")

BUCKET = settings.MINIO_BUCKET_MODELS
PROD_KEY = "production/model.pt"
PROD_META = "production/meta.json"

_client = None


def client():
    global _client
    if _client is None:
        _client = Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
            region=settings.MINIO_REGION,
        )
    return _client


def ensure_bucket():
    c = client()
    if not c.bucket_exists(BUCKET):
        c.make_bucket(BUCKET)


def put_bytes(key, data, content_type="application/octet-stream"):
    ensure_bucket()
    client().put_object(BUCKET, key, io.BytesIO(data), length=len(data), content_type=content_type)


def get_bytes(key):
    response = client().get_object(BUCKET, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def put_staging(tag, data):
    put_bytes(f"staging/{tag}.pt", data)


def production_metadata():
    try:
        return json.loads(get_bytes(PROD_META).decode())
    except S3Error as err:
        if err.code == "NoSuchKey":
            return None
        raise


def prepare_production(data, meta):
    digest = hashlib.sha256(data).hexdigest()
    model_key = f"production/versions/{int(meta['version'])}-{digest}.pt"
    put_bytes(model_key, data)
    return {**meta, "model_key": model_key, "sha256": digest}


def activate_production(metadata):
    put_bytes(PROD_META, json.dumps(metadata, ensure_ascii=False).encode(), "application/json")


def load_production_checkpoint(metadata=None):
    import torch

    release = production_metadata() if metadata is None else metadata
    key = (release or {}).get("model_key", PROD_KEY)
    data = get_bytes(key)
    expected = (release or {}).get("sha256")
    if expected and hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Checksum checkpoint Production không khớp")
    return torch.load(io.BytesIO(data), map_location="cpu", weights_only=False)


def load_checkpoint(key):
    import torch

    data = get_bytes(key)
    return torch.load(io.BytesIO(data), map_location="cpu", weights_only=False)
