import logging
import os
import platform
import tempfile
import time

try:
    import resource
except ImportError:
    resource = None

import mlflow
import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms
from torchvision.transforms import InterpolationMode

from app.core.config import settings
from app.models.dermalitenet import DermaLiteNet
from app.services import mlflow_service
from app.services.checkpoint_service import deployment_checkpoint, normalize_checkpoint

logger = logging.getLogger("trainer")

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def _data_version():
    pointer = settings.DATASET_PATH.rstrip("/") + ".dvc"
    try:
        with open(pointer) as handle:
            for line in handle:
                stripped = line.strip().lstrip("- ")
                if stripped.startswith("md5:"):
                    return stripped.split("md5:", 1)[1].strip()
    except Exception as err:
        logger.warning("Khong doc duoc data version tu %s: %s", pointer, err)
    return "unversioned"


def _index_dataset(root):
    classes = sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))
    samples = []
    for label_idx, cls in enumerate(classes):
        folder = os.path.join(root, cls)
        for name in os.listdir(folder):
            if name.lower().endswith((".jpg", ".jpeg", ".png")):
                samples.append((os.path.join(folder, name), label_idx))
    return classes, samples


def _split(samples, val_fraction, seed):
    rng = np.random.default_rng(seed)
    by_label = {}
    for path, label in samples:
        by_label.setdefault(label, []).append(path)
    train, val = [], []
    for label, paths in by_label.items():
        paths = list(paths)
        rng.shuffle(paths)
        n_val = max(1, int(round(len(paths) * val_fraction)))
        val.extend((p, label) for p in paths[:n_val])
        train.extend((p, label) for p in paths[n_val:])
    return train, val


class _LesionDataset(Dataset):
    def __init__(self, samples, transform):
        self.samples = samples
        self.transform = transform

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        path, label = self.samples[idx]
        image = Image.open(path).convert("RGB")
        return self.transform(image), label


SUPPORTED_ARCHS = (
    "dermalitenet",
    "mobilenet_v3_small",
    "shufflenet_v2_x0_5",
    "squeezenet1_1",
)


def _system_profile():
    memory = {}
    try:
        with open("/proc/meminfo") as handle:
            for line in handle:
                key, value = line.split(":", 1)
                if key in {"MemTotal", "MemAvailable"}:
                    memory[key] = float(value.strip().split()[0]) / 1024
    except OSError:
        pass
    cpu_model = platform.processor() or platform.machine()
    try:
        with open("/proc/cpuinfo") as handle:
            for line in handle:
                if line.lower().startswith("model name"):
                    cpu_model = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    return {
        "device": "cpu",
        "cpu_model": cpu_model,
        "logical_cpu_count": os.cpu_count() or 1,
        "torch_threads": torch.get_num_threads(),
        "ram_total_mb": round(memory.get("MemTotal", 0.0), 1),
        "ram_available_mb": round(memory.get("MemAvailable", 0.0), 1),
        "python": platform.python_version(),
        "pytorch": str(torch.__version__),
    }


def _current_rss_mb():
    try:
        with open("/proc/self/statm") as handle:
            resident_pages = int(handle.read().split()[1])
        return resident_pages * os.sysconf("SC_PAGE_SIZE") / 1024**2
    except (OSError, ValueError, IndexError):
        return None


def _benchmark_model(model, image_size, device, warmup=5, runs=30):
    """Measure model-only batch=1 latency; preprocessing and I/O are excluded."""
    warmup = max(1, int(warmup))
    runs = max(5, int(runs))
    sample = torch.zeros(1, 3, image_size, image_size, device=device)
    model.eval()
    with torch.inference_mode():
        for _ in range(warmup):
            model(sample)
        timings = []
        for _ in range(runs):
            started = time.perf_counter()
            model(sample)
            timings.append((time.perf_counter() - started) * 1000)
    p50 = float(np.percentile(timings, 50))
    p95 = float(np.percentile(timings, 95))
    return {
        "latency_p50_ms": round(p50, 3),
        "latency_p95_ms": round(p95, 3),
        "throughput_images_per_sec": round(1000 / p50, 2) if p50 else 0.0,
        "benchmark_runs": runs,
    }


def _model_profile(model):
    total = sum(parameter.numel() for parameter in model.parameters())
    trainable = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
    return {
        "parameter_count": total,
        "trainable_parameter_count": trainable,
        "fp32_size_mb": round(total * 4 / 1024**2, 3),
    }


def _resolve_architectures(smoke):
    mode = smoke.get("comparison_mode", "single")
    selected = smoke.get("archs") or []
    if mode == "all":
        architectures = list(SUPPORTED_ARCHS)
    elif mode == "selected" and selected:
        architectures = list(dict.fromkeys(selected))
    else:
        mode = "single"
        architectures = [smoke.get("arch", "dermalitenet")]
    invalid = sorted(set(architectures) - set(SUPPORTED_ARCHS))
    if invalid:
        raise ValueError(f"Kien truc khong ho tro: {invalid}")
    return mode, architectures


def _sample_per_class(samples, n, seed):
    rng = np.random.default_rng(seed)
    by_label = {}
    for path, label in samples:
        by_label.setdefault(label, []).append(path)
    out = []
    for label, paths in by_label.items():
        paths = list(paths)
        rng.shuffle(paths)
        out.extend((p, label) for p in paths[:n])
    return out


def _build_model(arch, num_classes, freeze_backbone, pretrained=True, warm_start_state=None):
    if arch == "dermalitenet":
        try:
            model = DermaLiteNet(num_classes=num_classes, pretrained=pretrained)
        except Exception as err:
            logger.warning("Khong tai duoc pretrained weights (%s), dung weights=None", err)
            model = DermaLiteNet(num_classes=num_classes, pretrained=False)
        if freeze_backbone:
            model.features.requires_grad_(False)
        if warm_start_state is not None:
            try:
                model.load_state_dict(warm_start_state, strict=True)
                logger.warning("[%s] WARM-START tu Production (continual learning)", arch)
            except Exception as err:
                logger.warning("[%s] warm-start that bai (%s) -> dung pretrained", arch, err)
        return model

    builders = {
        "mobilenet_v3_small": (models.mobilenet_v3_small, getattr(models, "MobileNet_V3_Small_Weights", None)),
        "shufflenet_v2_x0_5": (models.shufflenet_v2_x0_5, getattr(models, "ShuffleNet_V2_X0_5_Weights", None)),
        "squeezenet1_1": (models.squeezenet1_1, getattr(models, "SqueezeNet1_1_Weights", None)),
    }
    if arch not in builders:
        raise ValueError(f"Kien truc khong ho tro: {arch} (chon trong {SUPPORTED_ARCHS})")
    builder, weights_enum = builders[arch]
    weights = weights_enum.IMAGENET1K_V1 if (pretrained and weights_enum is not None) else None
    try:
        model = builder(weights=weights)
    except Exception as err:
        logger.warning("Khong tai duoc pretrained weights (%s), dung weights=None", err)
        model = builder(weights=None)
    if freeze_backbone:
        for param in model.parameters():
            param.requires_grad = False
    if arch == "shufflenet_v2_x0_5":
        model.fc = nn.Linear(model.fc.in_features, num_classes)
    elif arch == "mobilenet_v3_small":
        model.classifier[3] = nn.Linear(model.classifier[3].in_features, num_classes)
    else:
        model.classifier[1] = nn.Conv2d(512, num_classes, kernel_size=1)
        model.num_classes = num_classes
    if warm_start_state is not None:
        try:
            model.load_state_dict(warm_start_state, strict=True)
            logger.warning("[%s] WARM-START tu Production (continual learning)", arch)
        except Exception as err:
            logger.warning("[%s] warm-start that bai (%s) -> dung pretrained", arch, err)
    return model


def _evaluate(model, loader, device, num_classes, mel_index):
    model.eval()
    confusion = np.zeros((num_classes, num_classes), dtype=np.int64)
    with torch.no_grad():
        for images, labels in loader:
            preds = model(images.to(device)).argmax(dim=1).cpu().numpy()
            for true, pred in zip(labels.numpy(), preds):
                confusion[true, pred] += 1
    total = confusion.sum()
    accuracy = float(np.trace(confusion) / total) if total else 0.0
    f1s = []
    for c in range(num_classes):
        tp = confusion[c, c]
        fp = confusion[:, c].sum() - tp
        fn = confusion[c, :].sum() - tp
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1s.append(2 * precision * recall / (precision + recall) if (precision + recall) else 0.0)
    macro_f1 = float(np.mean(f1s))
    mel_support = confusion[mel_index, :].sum()
    melanoma_recall = float(confusion[mel_index, mel_index] / mel_support) if mel_support else 0.0
    return {"accuracy": round(accuracy, 4), "macro_f1": round(macro_f1, 4), "melanoma_recall": round(melanoma_recall, 4)}


def _eval_transform(image_size, mean=IMAGENET_MEAN, std=IMAGENET_STD):
    return transforms.Compose([
        transforms.Resize(
            (image_size, image_size),
            interpolation=InterpolationMode.BICUBIC,
            antialias=True,
        ),
        transforms.ToTensor(),
        transforms.Normalize(mean, std),
    ])


def evaluate_checkpoint_on_val(checkpoint, batch_size=32):
    """Chấm 1 checkpoint trên đúng data/val bằng cùng pipeline -> dùng cho gate (so cùng nguồn)."""
    val_root = settings.DATASET_VAL_PATH
    if not os.path.isdir(val_root):
        return None
    checkpoint = normalize_checkpoint(checkpoint)
    classes = checkpoint["classes"]
    arch = checkpoint["model_name"]
    image_size = checkpoint.get("image_size", settings.IMAGE_SIZE)
    device = torch.device("cpu")
    model = _build_model(arch, len(classes), freeze_backbone=False, pretrained=False).to(device)
    model.load_state_dict(checkpoint["state_dict"])
    val_classes, raw_val = _index_dataset(val_root)
    name_to_idx = {c: i for i, c in enumerate(classes)}
    val_samples = [(p, name_to_idx[val_classes[lab]]) for p, lab in raw_val if val_classes[lab] in name_to_idx]
    if set(val_classes) != set(classes) or {label for _, label in val_samples} != set(range(len(classes))) or "mel" not in classes:
        raise ValueError("Tập validation cần đủ ảnh của tất cả lớp trong checkpoint")
    mel_index = classes.index("mel")
    transform = _eval_transform(image_size, checkpoint["mean"], checkpoint["std"])
    loader = DataLoader(_LesionDataset(val_samples, transform), batch_size=batch_size, shuffle=False)
    metrics = _evaluate(model, loader, device, len(classes), mel_index)
    metrics.update(_model_profile(model))
    metrics.update(_benchmark_model(model, image_size, device))
    logger.warning("Re-eval Production tren data/val (%s anh): %s", len(val_samples), metrics)
    return metrics


def _train_one(arch, train_loader, val_loader, n_train, n_val, classes, mel_index,
               image_size, epochs, batch_size, learning_rate, freeze_backbone, data_version, tag, seed,
               warm_start_state=None, trigger_reason="manual", benchmark_warmup=5,
               benchmark_runs=30, system_profile=None):
    logger.warning("=== Train kien truc [%s] (tag=%s) ===", arch, tag)
    total_started = time.perf_counter()
    cpu_started = time.process_time()
    rss_before = _current_rss_mb()
    torch.manual_seed(seed)
    device = torch.device("cpu")
    model = _build_model(arch, len(classes), freeze_backbone, warm_start_state=warm_start_state).to(device)
    model_metrics = _model_profile(model)
    criterion = nn.CrossEntropyLoss()
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.Adam(params, lr=learning_rate)

    train_started = time.perf_counter()
    for epoch in range(epochs):
        model.train()
        running = 0.0
        for images, labels in train_loader:
            optimizer.zero_grad()
            loss = criterion(model(images.to(device)), labels.to(device))
            loss.backward()
            optimizer.step()
            running += loss.item()
        logger.warning("[%s] Epoch %s/%s loss=%.4f", arch, epoch + 1, epochs, running / max(1, len(train_loader)))
    train_seconds = time.perf_counter() - train_started

    eval_started = time.perf_counter()
    metrics = _evaluate(model, val_loader, device, len(classes), mel_index)
    eval_seconds = time.perf_counter() - eval_started
    metrics.update(model_metrics)
    metrics.update(_benchmark_model(
        model, image_size, device, warmup=benchmark_warmup, runs=benchmark_runs
    ))
    metrics.update({
        "train_seconds": round(train_seconds, 3),
        "eval_seconds": round(eval_seconds, 3),
        "train_images_per_sec": round((n_train * epochs) / train_seconds, 2) if train_seconds else 0.0,
    })
    rss_values = {"process_rss_before_mb": rss_before, "process_rss_after_mb": _current_rss_mb()}
    if resource is not None:
        divisor = 1024**2 if platform.system() == "Darwin" else 1024
        rss_values["process_peak_rss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor
    metrics.update({key: round(value, 1) for key, value in rss_values.items() if value is not None})

    mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
    mlflow.set_experiment(settings.MLFLOW_EXPERIMENT)
    with tempfile.TemporaryDirectory() as folder:
        ckpt_path = os.path.join(folder, f"model_{arch}_{tag}.pt")
        torch.save(deployment_checkpoint(
            model=model,
            model_name=arch,
            classes=classes,
            version=tag,
            data_version=data_version,
            image_size=image_size,
            mean=IMAGENET_MEAN,
            std=IMAGENET_STD,
        ), ckpt_path)
        total_seconds = time.perf_counter() - total_started
        cpu_seconds = time.process_time() - cpu_started
        logical_cpus = max(1, int((system_profile or {}).get("logical_cpu_count", 1)))
        metrics["checkpoint_size_mb"] = round(os.path.getsize(ckpt_path) / 1024**2, 3)
        metrics["total_run_seconds"] = round(total_seconds, 3)
        metrics["process_cpu_seconds"] = round(cpu_seconds, 3)
        metrics["process_cpu_percent_one_core"] = round(cpu_seconds / total_seconds * 100, 1) if total_seconds else 0.0
        metrics["process_cpu_percent_capacity"] = (
            round(cpu_seconds / total_seconds * 100 / logical_cpus, 1) if total_seconds else 0.0
        )
        logger.warning("[%s] quality + performance: %s", arch, metrics)
        with mlflow.start_run(run_name=f"smoke_{arch}_{tag}") as run:
            mlflow.log_params({
                "architecture": arch,
                "mode": "smoke",
                "epochs": epochs,
                "batch_size": batch_size,
                "learning_rate": learning_rate,
                "freeze_backbone": freeze_backbone,
                "n_train": n_train,
                "n_val": n_val,
                "data_version": data_version,
                "benchmark_device": "cpu",
                "benchmark_batch_size": 1,
                "cpu_model": (system_profile or {}).get("cpu_model", "unknown"),
                "logical_cpu_count": (system_profile or {}).get("logical_cpu_count", 0),
                "torch_threads": (system_profile or {}).get("torch_threads", 0),
            })
            mlflow.log_metrics(metrics)
            mlflow.log_artifact(ckpt_path, artifact_path="model")
            run_id = run.info.run_id

    candidate = mlflow_service.register_candidate(run_id, version_tag=tag, stage="Staging", trigger_reason=trigger_reason)
    return {**candidate, "arch": arch, "metrics": metrics, "data_version": data_version}


def train_smoke(config, trigger_reason="manual"):
    smoke = config.get("smoke", {})
    epochs = int(smoke.get("epochs", 3))
    batch_size = int(smoke.get("batch_size", 16))
    learning_rate = float(smoke.get("learning_rate", 0.001))
    freeze_backbone = bool(smoke.get("freeze_backbone", True))
    val_fraction = float(smoke.get("val_fraction", 0.3))
    seed = int(smoke.get("seed", 42))
    subset_per_class = smoke.get("subset_per_class")  # None => dùng hết số ảnh trong folder
    base_tag = smoke.get("version_tag", "smoke")
    comparison_mode, archs = _resolve_architectures(smoke)
    benchmark_warmup = int(smoke.get("benchmark_warmup", 5))
    benchmark_runs = int(smoke.get("benchmark_runs", 30))
    warm_start_production = bool(smoke.get("warm_start_production", False))
    system_profile = _system_profile()

    root = settings.DATASET_PATH
    if not os.path.isdir(root):
        raise FileNotFoundError(f"Khong tim thay dataset tai {root}")

    torch.manual_seed(seed)
    classes, full_samples = _index_dataset(root)
    total_in_folder = len(full_samples)
    # Ảnh người đã review (ingest đặt tên pred_*.jpg) -> LUÔN gom vào train, không để subsample bỏ rơi.
    reviewed = [(p, l) for (p, l) in full_samples if os.path.basename(p).startswith("pred_")]
    if subset_per_class:
        sampled = _sample_per_class(full_samples, int(subset_per_class), seed)
        seen = {p for p, _ in sampled}
        forced = [(p, l) for (p, l) in reviewed if p not in seen]
        samples = sampled + forced
        logger.warning("Folder %s anh; subset %s/lop=%s + %s anh review (luon gom) = %s anh",
                       total_in_folder, subset_per_class, len(sampled), len(forced), len(samples))
    else:
        samples = full_samples
        logger.warning("Dung TOAN BO %s anh (gom %s anh review)", len(samples), len(reviewed))
    mel_index = classes.index("mel") if "mel" in classes else 0

    # Warm-start: nạp weights Production hiện tại làm khởi tạo (continual learning) nếu cùng kiến trúc + lớp.
    prod_state = None
    prod_arch = None
    if warm_start_production:
        try:
            from app.services import model_store
            prod_ck = normalize_checkpoint(model_store.load_production_checkpoint())
            if prod_ck.get("classes") == classes:
                prod_state = prod_ck["state_dict"]
                prod_arch = prod_ck["model_name"]
                logger.warning("Co Production (%s) de warm-start", prod_arch)
        except Exception as err:
            logger.warning("Khong nap duoc Production de warm-start: %s", err)

    # Tập VAL cố định (data/val) để chấm điểm công bằng; nếu chưa có thì cắt ngẫu nhiên từ train.
    val_root = settings.DATASET_VAL_PATH
    fixed_val = []
    if os.path.isdir(val_root):
        val_classes, raw_val = _index_dataset(val_root)
        name_to_idx = {c: i for i, c in enumerate(classes)}
        fixed_val = [(p, name_to_idx[val_classes[lab]]) for p, lab in raw_val if val_classes[lab] in name_to_idx]
    if fixed_val:
        train_samples, val_samples = samples, fixed_val
        logger.warning("Tap VAL CO DINH (%s): %s anh", val_root, len(val_samples))
    else:
        train_samples, val_samples = _split(samples, val_fraction, seed)
        logger.warning("Chua co tap val -> cat ngau nhien %.0f%% tu train", val_fraction * 100)

    image_size = settings.IMAGE_SIZE
    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(
            image_size,
            scale=(0.82, 1.0),
            ratio=(0.90, 1.10),
            interpolation=InterpolationMode.BICUBIC,
            antialias=True,
        ),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.RandomRotation(180, interpolation=InterpolationMode.BILINEAR),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])
    eval_tf = _eval_transform(image_size)
    train_loader = DataLoader(_LesionDataset(train_samples, train_tf), batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(_LesionDataset(val_samples, eval_tf), batch_size=batch_size, shuffle=False)

    data_version = _data_version()
    logger.warning("Smoke mode=%s train %s kien truc %s | %s anh (%s train / %s val) | data=%s | may=%s",
                   comparison_mode, len(archs), archs, len(samples), len(train_samples), len(val_samples),
                   data_version, system_profile)

    candidates = []
    for arch in archs:
        tag = base_tag if len(archs) == 1 else f"{base_tag}_{arch}"
        warm = (
            prod_state
            if warm_start_production and prod_state is not None and arch == prod_arch
            else None
        )
        candidates.append(_train_one(
            arch, train_loader, val_loader, len(train_samples), len(val_samples), classes, mel_index,
            image_size, epochs, batch_size, learning_rate, freeze_backbone, data_version, tag, seed,
            warm_start_state=warm, trigger_reason=trigger_reason,
            benchmark_warmup=benchmark_warmup, benchmark_runs=benchmark_runs,
            system_profile=system_profile,
        ))

    best = max(candidates, key=lambda candidate: (
        candidate["metrics"]["macro_f1"],
        candidate["metrics"]["melanoma_recall"],
        -candidate["metrics"]["latency_p95_ms"],
    ))
    ranking = " | ".join(
        f"{candidate['arch']}: F1={candidate['metrics']['macro_f1']:.3f}, "
        f"P95={candidate['metrics']['latency_p95_ms']:.2f}ms, "
        f"train={candidate['metrics']['train_seconds']:.1f}s, "
        f"params={int(candidate['metrics']['parameter_count'])}"
        for candidate in candidates
    )
    logger.warning("SO SANH QUALITY + PERFORMANCE: %s -> BEST macro_f1 = %s", ranking, best["arch"])
    return {
        "best": best,
        "candidates": candidates,
        "data_version": data_version,
        "comparison_mode": comparison_mode,
        "system": system_profile,
    }
