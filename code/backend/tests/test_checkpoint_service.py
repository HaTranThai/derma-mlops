import pytest

from app.services.checkpoint_service import normalize_checkpoint


CLASSES = ["akiec", "bcc", "bkl", "df", "mel", "nv", "vasc"]


def test_normalize_dermalitenet_artifact():
    checkpoint = {
        "architecture": "dermalitenet",
        "architecture_version": 1,
        "model_state_dict": {"classifier.weight": object()},
        "class_names": CLASSES,
        "image_size": 224,
        "mean": [0.485, 0.456, 0.406],
        "std": [0.229, 0.224, 0.225],
        "temperature": 1.7,
        "split_signature": "abcdef1234567890",
        "status": "candidate_not_approved",
    }

    result = normalize_checkpoint(checkpoint)

    assert result["format"] == "dermalitenet"
    assert result["model_name"] == "dermalitenet"
    assert result["classes"] == CLASSES
    assert result["temperature"] == 1.7
    assert result["version"] == "split-abcdef123456"
    assert result["data_version"] == "abcdef1234567890"


def test_normalize_legacy_checkpoint_keeps_backward_compatibility():
    checkpoint = {
        "model_name": "mobilenet_v3_small",
        "classes": CLASSES,
        "state_dict": {"classifier.1.weight": object()},
        "version": "v2",
        "data_version": "data-v1",
    }

    result = normalize_checkpoint(checkpoint)

    assert result["format"] == "legacy"
    assert result["model_name"] == "mobilenet_v3_small"
    assert result["version"] == "v2"
    assert result["temperature"] == 1.0


@pytest.mark.parametrize("temperature", [0, -1, float("nan"), float("inf")])
def test_rejects_invalid_temperature(temperature):
    checkpoint = {
        "architecture": "dermalitenet",
        "model_state_dict": {"weight": object()},
        "class_names": CLASSES,
        "temperature": temperature,
    }

    with pytest.raises(ValueError, match="temperature"):
        normalize_checkpoint(checkpoint)


def test_rejects_missing_state_dict():
    with pytest.raises(ValueError, match="state_dict"):
        normalize_checkpoint({
            "architecture": "dermalitenet",
            "class_names": CLASSES,
        })


def test_rejects_wrong_dermalitenet_class_order():
    with pytest.raises(ValueError, match="Thứ tự lớp"):
        normalize_checkpoint({
            "architecture": "dermalitenet",
            "model_state_dict": {"weight": object()},
            "class_names": list(reversed(CLASSES)),
        })


def test_rejects_mismatched_num_classes():
    with pytest.raises(ValueError, match="num_classes"):
        normalize_checkpoint({
            "architecture": "dermalitenet",
            "model_state_dict": {"weight": object()},
            "class_names": CLASSES,
            "num_classes": 8,
        })
