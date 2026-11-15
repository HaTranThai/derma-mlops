import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")

from PIL import Image

from app.models.dermalitenet import DermaLiteNet
from app.services.gradcam_service import GradCAM
from app.services.model_service import ModelService, build_model
from app.services.trainer import (
    SUPPORTED_ARCHS,
    _benchmark_model,
    _model_profile,
    _resolve_architectures,
    _system_profile,
)


CLASSES = ["akiec", "bcc", "bkl", "df", "mel", "nv", "vasc"]


def _artifact(model, temperature=1.5):
    return {
        "architecture": "dermalitenet",
        "architecture_version": 1,
        "model_state_dict": model.state_dict(),
        "class_names": CLASSES,
        "image_size": 224,
        "mean": [0.485, 0.456, 0.406],
        "std": [0.229, 0.224, 0.225],
        "temperature": temperature,
        "split_signature": "unit-test-split",
        "format_version": 1,
        "status": "candidate_not_approved",
    }


def test_dermalitenet_shape_and_parameter_budget():
    model = DermaLiteNet(num_classes=7, pretrained=False).eval()
    output = model(torch.zeros(1, 3, 224, 224))

    assert output.shape == (1, 7)
    assert sum(parameter.numel() for parameter in model.parameters()) < 1_000_000


@pytest.mark.parametrize(
    "architecture",
    ["mobilenet_v3_small", "shufflenet_v2_x0_5", "squeezenet1_1"],
)
def test_comparison_models_are_lightweight(architecture):
    model = build_model(architecture, num_classes=7).eval()

    assert model(torch.zeros(1, 3, 224, 224)).shape == (1, 7)
    assert sum(parameter.numel() for parameter in model.parameters()) < 2_000_000


def test_benchmark_reports_runtime_and_machine_metrics():
    model = DermaLiteNet(num_classes=7, pretrained=False).eval()
    benchmark = _benchmark_model(model, 224, torch.device("cpu"), warmup=1, runs=5)
    model_profile = _model_profile(model)
    system = _system_profile()

    assert benchmark["latency_p50_ms"] > 0
    assert benchmark["latency_p95_ms"] >= benchmark["latency_p50_ms"]
    assert benchmark["throughput_images_per_sec"] > 0
    assert model_profile["parameter_count"] == 931_053
    assert system["logical_cpu_count"] >= 1
    assert system["ram_total_mb"] >= 0


def test_retrain_comparison_modes_are_explicit():
    assert _resolve_architectures({"comparison_mode": "single", "arch": "dermalitenet"}) == (
        "single", ["dermalitenet"]
    )
    assert _resolve_architectures({
        "comparison_mode": "selected",
        "archs": ["dermalitenet", "squeezenet1_1"],
    }) == ("selected", ["dermalitenet", "squeezenet1_1"])
    assert _resolve_architectures({"comparison_mode": "all"}) == ("all", list(SUPPORTED_ARCHS))


def test_model_service_loads_v9_artifact_and_calibrates_probabilities(tmp_path):
    model = DermaLiteNet(num_classes=7, pretrained=False).eval()
    path = tmp_path / "dermalitenet_candidate.pt"
    torch.save(_artifact(model, temperature=1.5), path)

    service = ModelService(model_path=str(path))
    image = Image.new("RGB", (300, 180), "white")
    result = service.predict_with_uncertainty(service.preprocess(image))

    assert service.model_name == "dermalitenet"
    assert service.checkpoint_format == "dermalitenet"
    assert service.temperature == 1.5
    assert result["probabilities"].shape == (7,)
    assert result["probabilities"].sum() == pytest.approx(1.0, abs=1e-6)
    assert 0.0 <= result["confidence_margin"] <= 1.0
    assert result["entropy"] >= 0.0


def test_gradcam_works_with_dermalitenet_target_layer(tmp_path):
    model = DermaLiteNet(num_classes=7, pretrained=False).eval()
    path = tmp_path / "dermalitenet_candidate.pt"
    torch.save(_artifact(model), path)
    service = ModelService(model_path=str(path))
    gradcam = GradCAM(service.model, service.target_layer)
    tensor = torch.zeros(1, 3, 224, 224)

    cam = gradcam.generate(tensor, class_idx=0)

    assert cam.ndim == 2
    assert cam.shape[0] > 0 and cam.shape[1] > 0
