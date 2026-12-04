import io

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torchvision import models, transforms
from torchvision.transforms import InterpolationMode

from app.core.config import settings
from app.models.dermalitenet import DermaLiteNet
from app.services.checkpoint_service import normalize_checkpoint

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def build_model(name, num_classes):
    if name == "mobilenet_v3_small":
        m = models.mobilenet_v3_small(weights=None)
        in_f = m.classifier[3].in_features
        m.classifier[3] = nn.Linear(in_f, num_classes)
    elif name == "shufflenet_v2_x0_5":
        m = models.shufflenet_v2_x0_5(weights=None)
        in_f = m.fc.in_features
        m.fc = nn.Linear(in_f, num_classes)
    elif name == "squeezenet1_1":
        m = models.squeezenet1_1(weights=None)
        m.classifier[1] = nn.Conv2d(512, num_classes, kernel_size=1)
        m.num_classes = num_classes
    elif name == "dermalitenet":
        m = DermaLiteNet(num_classes=num_classes, pretrained=False)
    else:
        raise ValueError(name)
    return m


def get_target_layer(model, name):
    if name in {"mobilenet_v3_small", "squeezenet1_1", "dermalitenet"}:
        return model.features[-1]
    if name == "shufflenet_v2_x0_5":
        return model.conv5
    raise ValueError(name)


class ModelService:
    def __init__(self, model_path=None, model_key=None, production_metadata=None):
        from app.services import model_store

        self.device = torch.device("cpu")
        if model_path:
            self.source = model_path
            checkpoint = torch.load(model_path, map_location=self.device, weights_only=False)
        elif model_key:
            self.source = f"{model_store.BUCKET}/{model_key}"
            checkpoint = model_store.load_checkpoint(model_key)
        else:
            self.source = f"{model_store.BUCKET}/{model_store.PROD_KEY}"
            checkpoint = (model_store.load_production_checkpoint() if production_metadata is None
                          else model_store.load_production_checkpoint(production_metadata))
        checkpoint = normalize_checkpoint(checkpoint)
        self.model_path = self.source
        self.checkpoint_format = checkpoint["format"]
        self.classes = list(checkpoint["classes"])
        self.model_name = checkpoint["model_name"]
        self.version_tag = checkpoint["version"]
        self.data_version = checkpoint["data_version"]
        self.image_size = int(checkpoint.get("image_size", settings.IMAGE_SIZE))
        self.mean = [float(value) for value in checkpoint["mean"]]
        self.std = [float(value) for value in checkpoint["std"]]
        self.temperature = float(checkpoint["temperature"])
        self.artifact_status = checkpoint.get("status")
        self.model_version = f"{self.model_name}_{self.version_tag}"
        model = build_model(self.model_name, len(self.classes))
        model.load_state_dict(checkpoint["state_dict"])
        model.to(self.device).eval()
        self.model = model
        self.target_layer = get_target_layer(model, self.model_name)
        self.transform = transforms.Compose([
            transforms.Resize(
                (self.image_size, self.image_size),
                interpolation=InterpolationMode.BICUBIC,
                antialias=True,
            ),
            transforms.ToTensor(),
            transforms.Normalize(self.mean, self.std),
        ])

    def load_image(self, raw_bytes):
        return Image.open(io.BytesIO(raw_bytes)).convert("RGB")

    def preprocess(self, image):
        return self.transform(image).unsqueeze(0).to(self.device)

    def predict(self, tensor):
        return self.predict_with_uncertainty(tensor)["probabilities"]

    def predict_with_uncertainty(self, tensor):
        with torch.no_grad():
            logits = self.model(tensor)
            probs = torch.softmax(logits / self.temperature, dim=1)[0]
            entropy = -(probs * probs.clamp_min(1e-12).log()).sum()
            top_values = probs.topk(min(2, probs.numel())).values
            margin = top_values[0] - top_values[1] if len(top_values) > 1 else top_values[0]
        return {
            "probabilities": probs.cpu().numpy(),
            "entropy": float(entropy.cpu()),
            "confidence_margin": float(margin.cpu()),
            "temperature": self.temperature,
        }

    def topk(self, probs, k=None):
        k = k or settings.TOP_K
        idx = np.argsort(probs)[::-1][:k]
        return [{"class": self.classes[int(i)], "probability": float(probs[int(i)])} for i in idx]
