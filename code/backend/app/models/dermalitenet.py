import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models


class ECA(nn.Module):
    """Efficient Channel Attention used by DermaLiteNet."""

    def __init__(self, kernel_size=5):
        super().__init__()
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.conv = nn.Conv1d(
            1, 1, kernel_size, padding=kernel_size // 2, bias=False
        )

    def forward(self, x):
        weights = self.pool(x).squeeze(-1).transpose(-1, -2)
        weights = self.conv(weights).transpose(-1, -2).unsqueeze(-1)
        return x * torch.sigmoid(weights)


class GeM(nn.Module):
    """Generalized mean pooling with the same constraints as the notebook."""

    def __init__(self, p=3.0, eps=1e-6):
        super().__init__()
        self.p = nn.Parameter(torch.tensor(float(p)))
        self.eps = eps

    def forward(self, x):
        p = self.p.clamp(min=1.0, max=6.0)
        pooled = F.adaptive_avg_pool2d(x.clamp(min=self.eps).pow(p), 1)
        return pooled.pow(1.0 / p)


class DermaLiteNet(nn.Module):
    """MobileNetV3-Small + ECA + GeM deployment model."""

    def __init__(self, num_classes=7, pretrained=False):
        super().__init__()
        weights = (
            models.MobileNet_V3_Small_Weights.IMAGENET1K_V1
            if pretrained
            else None
        )
        backbone = models.mobilenet_v3_small(weights=weights)
        self.embedding_dim = backbone.classifier[0].in_features
        self.features = backbone.features
        self.attention = ECA(kernel_size=5)
        self.pool = GeM(p=3.0)
        self.dropout = nn.Dropout(p=0.25)
        self.classifier = nn.Linear(self.embedding_dim, num_classes)

    def forward_features(self, x):
        return self.attention(self.features(x))

    def embedding(self, x):
        return self.pool(self.forward_features(x)).flatten(1)

    def classify_embedding(self, embedding):
        return self.classifier(self.dropout(embedding))

    def forward_with_embedding(self, x):
        embedding = self.embedding(x)
        return self.classify_embedding(embedding), embedding

    def forward(self, x):
        logits, _ = self.forward_with_embedding(x)
        return logits

