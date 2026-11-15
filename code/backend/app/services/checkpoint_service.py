import math


SUPPORTED_CHECKPOINT_FORMATS = {"legacy", "dermalitenet"}
DERMALITENET_CLASSES = ["akiec", "bcc", "bkl", "df", "mel", "nv", "vasc"]


def normalize_checkpoint(checkpoint):
    """Map legacy and DermaLiteNet artifacts to one serving contract."""
    if not isinstance(checkpoint, dict):
        raise ValueError("Checkpoint phải là dictionary")

    architecture = str(checkpoint.get("architecture", "")).lower()
    # A version suffix only changes artifact metadata; the state_dict layout is unchanged.
    is_dermalitenet = architecture == "dermalitenet" or architecture.startswith("dermalitenet_")
    if is_dermalitenet:
        classes = checkpoint.get("class_names")
        state_dict = checkpoint.get("model_state_dict")
        split_signature = checkpoint.get("split_signature") or ""
        version = (
            checkpoint.get("version")
            or checkpoint.get("version_tag")
            or (f"split-{split_signature[:12]}" if split_signature else "artifact-v1")
        )
        normalized = {
            "format": "dermalitenet",
            "model_name": "dermalitenet",
            "classes": classes,
            "state_dict": state_dict,
            "version": str(version),
            "data_version": checkpoint.get("data_version") or split_signature or "unversioned",
            "image_size": checkpoint.get("image_size", 224),
            "mean": checkpoint.get("mean", [0.485, 0.456, 0.406]),
            "std": checkpoint.get("std", [0.229, 0.224, 0.225]),
            "temperature": checkpoint.get("temperature", 1.0),
            "status": checkpoint.get("status"),
            "metadata": checkpoint,
        }
    else:
        normalized = {
            "format": "legacy",
            "model_name": checkpoint.get("model_name"),
            "classes": checkpoint.get("classes"),
            "state_dict": checkpoint.get("state_dict"),
            "version": str(checkpoint.get("version", "unversioned")),
            "data_version": checkpoint.get("data_version") or checkpoint.get("version", "unversioned"),
            "image_size": checkpoint.get("image_size", 224),
            "mean": checkpoint.get("mean", [0.485, 0.456, 0.406]),
            "std": checkpoint.get("std", [0.229, 0.224, 0.225]),
            "temperature": checkpoint.get("temperature", 1.0),
            "status": checkpoint.get("status"),
            "metadata": checkpoint,
        }

    _validate(normalized)
    return normalized


def _validate(checkpoint):
    if not checkpoint["model_name"]:
        raise ValueError("Checkpoint thiếu tên kiến trúc")
    if not isinstance(checkpoint["classes"], (list, tuple)) or len(checkpoint["classes"]) < 2:
        raise ValueError("Checkpoint thiếu danh sách lớp hợp lệ")
    if len(set(checkpoint["classes"])) != len(checkpoint["classes"]):
        raise ValueError("Danh sách lớp trong checkpoint bị trùng")
    if (
        checkpoint["format"] == "dermalitenet"
        and list(checkpoint["classes"]) != DERMALITENET_CLASSES
    ):
        raise ValueError("Thứ tự lớp DermaLiteNet không khớp artifact HAM10000")
    declared_classes = checkpoint["metadata"].get("num_classes")
    if declared_classes is not None and int(declared_classes) != len(checkpoint["classes"]):
        raise ValueError("num_classes không khớp danh sách lớp")
    if not isinstance(checkpoint["state_dict"], dict):
        raise ValueError("Checkpoint thiếu model state_dict")
    if int(checkpoint["image_size"]) <= 0:
        raise ValueError("image_size phải lớn hơn 0")
    for key in ("mean", "std"):
        values = checkpoint[key]
        if not isinstance(values, (list, tuple)) or len(values) != 3:
            raise ValueError(f"{key} phải có đúng 3 giá trị")
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError(f"{key} chứa giá trị không hợp lệ")
    if any(float(value) <= 0 for value in checkpoint["std"]):
        raise ValueError("std phải lớn hơn 0")
    temperature = float(checkpoint["temperature"])
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature phải là số dương hữu hạn")


def deployment_checkpoint(model, model_name, classes, version, data_version,
                          image_size, mean, std, temperature=1.0):
    """Create the canonical checkpoint emitted by in-system smoke training."""
    return {
        "classes": list(classes),
        "model_name": model_name,
        "version": str(version),
        "data_version": data_version,
        "image_size": int(image_size),
        "mean": list(mean),
        "std": list(std),
        "temperature": float(temperature),
        "state_dict": model.state_dict(),
    }
