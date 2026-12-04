import hashlib
import io
import logging
import os
import subprocess
import tempfile
from contextlib import contextmanager

from minio.error import S3Error
from PIL import Image

from app.core.config import settings
from app.db.database import pool
from app.repositories import review_repository
from app.services.storage_service import StorageService

logger = logging.getLogger("ingest")

REPO_DIR = "/app"
DVC_REMOTE = "minio_internal"
WORKSPACE_LEASE = 53570724


@contextmanager
def workspace_lease():
    with pool.connection() as conn:
        row = conn.execute("SELECT pg_try_advisory_xact_lock(%s) AS locked", (WORKSPACE_LEASE,)).fetchone()
        yield row["locked"]


def _holdout_hash_set():
    """md5 của toàn bộ ảnh val + test -> chặn leak: ảnh trùng byte không được vào train."""
    base = os.path.dirname(os.path.abspath(settings.DATASET_PATH))
    hashes = set()
    for name in ("val", "test"):
        root = os.path.join(base, name)
        if not os.path.isdir(root):
            raise FileNotFoundError(f"Thiếu tập đối chứng {name}")
        dataset_hashes = set()
        for cls in os.listdir(root):
            cls_dir = os.path.join(root, cls)
            if not os.path.isdir(cls_dir):
                continue
            for fname in os.listdir(cls_dir):
                if fname.lower().endswith((".jpg", ".jpeg", ".png")):
                    with open(os.path.join(cls_dir, fname), "rb") as handle:
                        dataset_hashes.add(hashlib.md5(handle.read()).hexdigest())
        if not dataset_hashes:
            raise ValueError(f"Tập đối chứng {name} chưa có ảnh")
        hashes.update(dataset_hashes)
    logger.info("Leak-guard: nạp %s hash ảnh val/test", len(hashes))
    return hashes


def _read_data_version():
    pointer = settings.DATASET_PATH.rstrip("/") + ".dvc"
    try:
        with open(pointer) as handle:
            for line in handle:
                stripped = line.strip().lstrip("- ")
                if stripped.startswith("md5:"):
                    return stripped.split("md5:", 1)[1].strip()
    except Exception:
        return None
    return None


def _dvc_commit():
    rel = os.path.relpath(settings.DATASET_PATH, REPO_DIR)
    add = subprocess.run(["dvc", "add", rel], cwd=REPO_DIR, capture_output=True, text=True)
    if add.returncode != 0:
        logger.warning("dvc add loi: %s", add.stderr.strip())
        return None, f"add_error: {add.stderr.strip()[:200]}"
    push = subprocess.run(["dvc", "push", "-r", DVC_REMOTE, f"{rel}.dvc"],
                          cwd=REPO_DIR, capture_output=True, text=True)
    if push.returncode != 0:
        logger.warning("dvc push loi: %s", push.stderr.strip())
        return None, f"push_error: {push.stderr.strip()[:200]}"
    data_version = _read_data_version()
    return (data_version, "pushed") if data_version else (None, "missing_data_version")


def ingest_reviews(run_dvc=True):
    with workspace_lease() as locked:
        if not locked:
            return {"ingested": 0, "leaked": 0, "invalid": 0, "by_label": {},
                    "data_version": None, "dvc": "busy", "blocked": True}
        return ingest_locked(run_dvc=run_dvc)


def ingest_locked(run_dvc=True):
    rows = review_repository.list_uningested_reviewed()
    if not rows:
        return {"ingested": 0, "leaked": 0, "invalid": 0, "by_label": {},
                "data_version": _read_data_version(), "dvc": "skipped", "note": "khong co review moi"}

    storage = StorageService()
    holdout = _holdout_hash_set()
    classes = {name for name in os.listdir(settings.DATASET_PATH)
               if os.path.isdir(os.path.join(settings.DATASET_PATH, name))}
    if not classes:
        raise ValueError("Tập train chưa có thư mục lớp")
    written, leaked, invalid, retryable = [], [], [], []
    by_label = {}

    for row in rows:
        label = row["review_label"]
        pid = row["prediction_id"]
        if label not in classes:
            invalid.append(pid)
            continue
        try:
            data, _ = storage.get_object(row["image_key"])
        except Exception as err:
            if isinstance(err, S3Error) and err.code == "NoSuchKey":
                invalid.append(pid)
            else:
                logger.warning("Chưa đọc được ảnh review %s: %s", pid, err)
                retryable.append(pid)
            continue
        try:
            with Image.open(io.BytesIO(data)) as image:
                image.verify()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            invalid.append(pid)
            continue
        if hashlib.md5(data).hexdigest() in holdout:
            logger.warning("LEAK chan: anh review %s trung byte voi val/test -> KHONG vao train", pid)
            leaked.append(pid)
            continue
        dest_dir = os.path.join(settings.DATASET_PATH, label)
        with tempfile.NamedTemporaryFile(dir=dest_dir, suffix=".upload", delete=False) as handle:
            pending_path = handle.name
        try:
            with open(pending_path, "wb") as handle:
                handle.write(data)
            os.replace(pending_path, os.path.join(dest_dir, f"{pid}.jpg"))
        finally:
            if os.path.exists(pending_path):
                os.unlink(pending_path)
        written.append(pid)
        by_label[label] = by_label.get(label, 0) + 1

    data_version, dvc_status = (None, "skipped")
    if written and run_dvc:
        data_version, dvc_status = _dvc_commit()

    committed = dvc_status == "pushed" and bool(data_version)
    if committed:
        review_repository.mark_ingested(written, data_version)
    if leaked:
        review_repository.mark_ingested(leaked, "leak_skipped")
    if invalid:
        review_repository.mark_ingested(invalid, "invalid")

    logger.warning("Ingest: %s vao train | %s leak (loai) | %s anh hong | dvc=%s | data_version=%s",
                   len(written), len(leaked), len(invalid), dvc_status, data_version)
    return {
        "ingested": len(written) if committed else 0,
        "pending": len(retryable) + (0 if committed else len(written)),
        "blocked": bool(written and not committed) or bool(retryable),
        "leaked": len(leaked),
        "invalid": len(invalid),
        "by_label": by_label,
        "data_version": data_version if committed else (_read_data_version() if not written else None),
        "dvc": dvc_status,
        "marked": committed,
    }
