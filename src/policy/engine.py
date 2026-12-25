from pathlib import Path
import math
import yaml

ACTIONS = ('ALLOW', 'ALERT', 'QUARANTINE', 'BLOCK')


def load_policy(path='configs/policy.yaml'):
    policy = yaml.safe_load(Path(path).read_text())
    for key in ('class_weights', 'entity_weights'):
        if not isinstance(policy[key], dict) or any(type(v) is not int or v < 0 for v in policy[key].values()):
            raise ValueError(f'Invalid {key}')
    for key in ('moire_weight', 'external_weight', 'contractor_weight', 'low_confidence_weight'):
        if type(policy[key]) is not int or policy[key] < 0:
            raise ValueError(f'Invalid {key}')
    if not 0 <= policy['low_confidence_threshold'] <= 1:
        raise ValueError('Invalid confidence threshold')
    thresholds = [policy['thresholds'][a] for a in ACTIONS[1:]]
    if any(type(v) is not int for v in thresholds) or not 0 < thresholds[0] < thresholds[1] < thresholds[2] <= 100:
        raise ValueError('Invalid action thresholds')
    return policy


def decide(classification, entity_counts, screen_detection, context, policy, errors=()):
    reasons = {}
    issues = list(errors)
    label = classification.get('label')
    confidence = classification.get('confidence')
    if label not in policy['class_weights']:
        issues.append('classification_unavailable')
    else:
        reasons['class:' + label] = policy['class_weights'][label]
    if not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
        issues.append('confidence_unavailable')
    elif confidence < policy['low_confidence_threshold']:
        reasons['low_confidence'] = policy['low_confidence_weight']
    for key, weight in policy['entity_weights'].items():
        count = entity_counts.get(key, 0)
        if type(count) is not int or count < 0:
            issues.append('invalid_entity_count')
        elif count:
            reasons['entity:' + key] = weight
    flag = screen_detection.get('is_screen_photo')
    if flag is True:
        reasons['moire'] = policy['moire_weight']
    elif flag is not False:
        issues.append('screen_detection_unavailable')
    destination = context.get('destination')
    if destination == 'external':
        reasons['external_destination'] = policy['external_weight']
    elif destination != 'internal':
        issues.append('unknown_destination')
    role = context.get('role')
    if role == 'contractor':
        reasons['contractor'] = policy['contractor_weight']
    elif role != 'employee':
        issues.append('unknown_role')
    raw = sum(reasons.values())
    score = min(100, raw)
    action = 'ALLOW'
    for candidate in ACTIONS[1:]:
        if score >= policy['thresholds'][candidate]:
            action = candidate
    if issues and ACTIONS.index(action) < ACTIONS.index('QUARANTINE'):
        action = 'QUARANTINE'
    return {'risk_score': score, 'action': action, 'reasons': reasons,
            'analysis_errors': sorted(set(issues)), 'policy_version': str(policy['version'])}
