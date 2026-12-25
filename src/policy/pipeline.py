import time
from src.policy.engine import decide, load_policy


class DLPPipeline:
    def __init__(self, policy_path='configs/policy.yaml'):
        import torch
        from src.classification.model import load_classifier
        torch.set_num_threads(4)
        self.model, self.classes = load_classifier()
        self.policy = load_policy(policy_path)

    def inspect(self, path, context):
        from src.classification.model import classify_image
        from src.classification.screen_detector import detect_screen_photo
        from src.ocr.extractor import extract_text
        from src.detection.entities import detect_entities, summarize_entities
        start = time.perf_counter()
        errors = []
        classification, screen, counts = {}, {}, {}
        try:
            classification = classify_image(path, self.model, self.classes)
        except Exception:
            errors.append('classification_failed')
        try:
            screen = detect_screen_photo(path)
        except Exception:
            errors.append('fft_failed')
        try:
            counts = summarize_entities(detect_entities(extract_text(path)))
        except Exception:
            errors.append('ocr_failed')
        result = decide(classification, counts, screen, context, self.policy, errors)
        return {'classification': classification, 'screen_detection': screen,
                'entity_counts': counts, 'context': dict(context), **result,
                'processing_seconds': round(time.perf_counter() - start, 4)}
