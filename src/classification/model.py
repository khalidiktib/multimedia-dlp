from pathlib import Path

import torch
from PIL import Image
from torch import nn
from torchvision import transforms
from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small


def image_transform():
    # Keep the full document, including its edges.
    return transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])


def build_model(num_classes, pretrained=False):
    weights = MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
    model = mobilenet_v3_small(weights=weights)
    for param in model.features.parameters():
        param.requires_grad = False
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, num_classes)
    return model


def load_classifier(path='models/mobilenet_dlp.pt'):
    checkpoint = torch.load(Path(path), map_location='cpu', weights_only=True)
    classes = checkpoint['classes']
    model = build_model(len(classes))
    model.load_state_dict(checkpoint['state_dict'])
    model.eval()
    return model, classes


@torch.inference_mode()
def classify_image(image_path, model, classes):
    with Image.open(image_path) as image:
        tensor = image_transform()(image.convert('RGB')).unsqueeze(0)
    probs = model(tensor).softmax(dim=1)[0]
    index = int(probs.argmax())
    return {'label': classes[index], 'confidence': float(probs[index]),
            'probabilities': {name: float(p) for name, p in zip(classes, probs)}}
