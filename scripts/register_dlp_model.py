"""Record the existing validation run; register a candidate, not a production model."""
import csv
import hashlib
import json
import subprocess
from pathlib import Path


def sha256(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def main():
    import mlflow
    import mlflow.pytorch
    import numpy as np
    import torch
    from mlflow.models import infer_signature
    from mlflow import MlflowClient
    from src.classification.model import load_classifier

    checkpoint = Path('models/mobilenet_dlp.pt')
    history = Path('results/metrics/classification_history.csv')
    metrics = Path('results/metrics/classification_metrics.csv')
    screen = Path('models/screen_detector.json')
    policy = Path('configs/policy.yaml')
    with history.open(newline='') as f:
        rows = list(csv.DictReader(f))
    saved = torch.load(checkpoint, map_location='cpu', weights_only=True)
    selected = next(row for row in rows if int(row['epoch']) == int(saved['epoch']))
    if float(selected['val_macro_f1']) != max(float(r['val_macro_f1']) for r in rows):
        raise ValueError('Checkpoint epoch does not match best validation F1')
    model, classes = load_classifier(checkpoint)
    model.eval()
    x = np.zeros((1, 3, 224, 224), dtype=np.float32)
    with torch.inference_mode():
        y = model(torch.from_numpy(x)).numpy()
    signature = infer_signature(x, y)
    torch.set_num_threads(4)
    git_commit = subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip()
    mlflow.set_tracking_uri('http://127.0.0.1:5000')
    mlflow.set_experiment('Multimedia DLP - MobileNetV3')
    name = 'multimedia-dlp-mobilenetv3'
    with mlflow.start_run(run_name='phase4-validation-replay') as run:
        mlflow.set_tags({'evaluation_split':'validation','recording_mode':'retrospective',
                         'dataset_type':'synthetic','registration_git_commit':git_commit})
        mlflow.log_params({'architecture':'mobilenet_v3_small','epochs':len(rows),'selected_epoch':saved['epoch'],
                           'train_images':280,'validation_images':60,'classes':len(classes),'seed':42,
                           'checkpoint_sha256':sha256(checkpoint)})
        for row in rows:
            mlflow.log_metrics({k:float(v) for k,v in row.items() if k!='epoch'},step=int(row['epoch']))
        mlflow.log_metrics({'selected_val_accuracy':float(selected['val_accuracy']),
                            'selected_val_macro_f1':float(selected['val_macro_f1'])})
        for p in [checkpoint, history, metrics, screen, policy]:
            mlflow.log_artifact(str(p),artifact_path='reproducibility')
        mlflow.log_dict({'classes':classes,'input':'normalized RGB NCHW float32 224x224',
                         'output':'logits in class order'},'model_contract.json')
        info = mlflow.pytorch.log_model(model, name='mobilenetv3', signature=signature,
                                        input_example=x, metadata={'classes':classes})
        registered = mlflow.register_model(info.model_uri, name)
        client = MlflowClient()
        client.set_registered_model_alias(name,'candidate',registered.version)
        client.set_model_version_tag(name, registered.version,'checkpoint_sha256',sha256(checkpoint))
        client.set_model_version_tag(name, registered.version,'evaluation_split','validation')
        manifest = {'run_id':run.info.run_id,'model_name':name,'version':str(registered.version),
                    'alias':'candidate','checkpoint_sha256':sha256(checkpoint),
                    'registration_git_commit':git_commit,'validation_accuracy':float(selected['val_accuracy']),
                    'validation_macro_f1':float(selected['val_macro_f1']), 'selected_epoch':int(saved['epoch']),
                    'screen_detector_sha256':sha256(screen),'policy_sha256':sha256(policy)}
    out=Path('results/metrics/mlflow_model_manifest.json')
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(manifest,indent=2))

if __name__ == '__main__':
    main()
