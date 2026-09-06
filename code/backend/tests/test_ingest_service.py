import hashlib
import io

from PIL import Image

from app.services import ingest_service


def _image_bytes(color, image_format="JPEG"):
    output = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(output, format=image_format)
    return output.getvalue()


class FakeStorage:
    objects = {}

    def get_object(self, key):
        return self.objects[key], "image/jpeg"


def test_ingest_reviews_writes_valid_image_and_marks_data_version(tmp_path, monkeypatch):
    dataset = tmp_path / "subset"
    (dataset / "mel").mkdir(parents=True)
    raw = _image_bytes("red")
    FakeStorage.objects = {"images/pred_ok.jpg": raw}
    marked = []

    monkeypatch.setattr(ingest_service.settings, "DATASET_PATH", str(dataset))
    monkeypatch.setattr(ingest_service, "StorageService", FakeStorage)
    monkeypatch.setattr(ingest_service, "_holdout_hash_set", lambda: set())
    monkeypatch.setattr(ingest_service, "_dvc_commit", lambda: ("data-v2", "pushed"))
    monkeypatch.setattr(
        ingest_service.review_repository,
        "list_uningested_reviewed",
        lambda: [{"prediction_id": "pred_ok", "review_label": "mel", "image_key": "images/pred_ok.jpg"}],
    )
    monkeypatch.setattr(
        ingest_service.review_repository,
        "mark_ingested",
        lambda ids, version: marked.append((list(ids), version)),
    )

    result = ingest_service.ingest_reviews()

    assert result == {
        "ingested": 1,
        "leaked": 0,
        "invalid": 0,
        "by_label": {"mel": 1},
        "data_version": "data-v2",
        "dvc": "pushed",
        "marked": True,
    }
    assert (dataset / "mel" / "pred_ok.jpg").read_bytes() == raw
    assert marked == [(["pred_ok"], "data-v2")]


def test_ingest_reviews_rejects_holdout_duplicate_invalid_label_and_broken_image(tmp_path, monkeypatch):
    dataset = tmp_path / "subset"
    (dataset / "mel").mkdir(parents=True)
    duplicate = _image_bytes("blue")
    FakeStorage.objects = {
        "duplicate.jpg": duplicate,
        "invalid-label.jpg": _image_bytes("green"),
        "broken.jpg": b"not-an-image",
    }
    marked = []

    monkeypatch.setattr(ingest_service.settings, "DATASET_PATH", str(dataset))
    monkeypatch.setattr(ingest_service, "StorageService", FakeStorage)
    monkeypatch.setattr(
        ingest_service,
        "_holdout_hash_set",
        lambda: {hashlib.md5(duplicate).hexdigest()},
    )
    monkeypatch.setattr(
        ingest_service.review_repository,
        "list_uningested_reviewed",
        lambda: [
            {"prediction_id": "pred_leak", "review_label": "mel", "image_key": "duplicate.jpg"},
            {"prediction_id": "pred_label", "review_label": "unknown", "image_key": "invalid-label.jpg"},
            {"prediction_id": "pred_broken", "review_label": "mel", "image_key": "broken.jpg"},
        ],
    )
    monkeypatch.setattr(
        ingest_service.review_repository,
        "mark_ingested",
        lambda ids, version: marked.append((list(ids), version)),
    )

    result = ingest_service.ingest_reviews(run_dvc=False)

    assert result["ingested"] == 0
    assert result["leaked"] == 1
    assert result["invalid"] == 2
    assert result["dvc"] == "skipped"
    assert not list((dataset / "mel").iterdir())
    assert marked == [(["pred_leak"], "leak_skipped"), (["pred_label", "pred_broken"], "invalid")]


def test_ingest_reviews_skips_services_when_queue_is_empty(monkeypatch):
    monkeypatch.setattr(ingest_service.review_repository, "list_uningested_reviewed", lambda: [])
    monkeypatch.setattr(ingest_service, "_read_data_version", lambda: "data-v1")

    result = ingest_service.ingest_reviews()

    assert result["ingested"] == 0
    assert result["data_version"] == "data-v1"
    assert result["dvc"] == "skipped"
