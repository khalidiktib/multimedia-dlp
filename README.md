# Multimedia DLP — Détection de fuite de documents et d'images

Projet 5 — INPT. Prototype de Data Loss Prevention pour images PNG/JPEG et documents PDF. Le système combine classification visuelle, OCR, détection d'entités sensibles, analyse fréquentielle du moiré, politique de risque, tatouage invisible et supervision SOC.

> **Laboratoire uniquement.** Les résultats proviennent du jeu de validation synthétique. La robustesse du tatouage est partielle et les audits de sécurité révèlent des vulnérabilités résiduelles. Ne pas exposer ce service à Internet ni l'utiliser avec des données réelles sans durcissement.

## Architecture

```mermaid
flowchart TD
    U[Utilisateur authentifié] --> A[FastAPI / JWT / RBAC]
    A --> C[MobileNetV3]
    A --> O[OCR et entités]
    A --> F[FFT et moiré]
    C --> P[Politique DLP YAML]
    O --> P
    F --> P
    P -->|ALLOW ou ALERT| W[Tatouage authentifié]
    W --> M[MinIO : exports chiffrés]
    P -->|QUARANTINE| Q[MinIO : quarantaine chiffrée]
    P -->|BLOCK| B[Export refusé]
    P --> D[PostgreSQL : audit]
    D --> S[Synchronisation SIEM]
    S --> E[Elasticsearch]
    E --> K[Kibana : dashboard et alertes]
```

## Résultats expérimentaux

| Indicateur | Valeur observée |
|---|---:|
| Dataset | 400 images synthétiques, 280/60/60 train/val/test |
| Accuracy et F1 macro du classifieur (val) | 100 % |
| Accuracy du détecteur de moiré (val) | 86,7 % |
| Rappel CIN / e-mail / téléphone / IBAN (val) | 88,9 % / 53,3 % / 100 % / 100 % |
| Images sensibles externes bloquées (val) | 45/45 |
| Images neutres externes restreintes (val) | 0/15 (15 alertées, export permis) |
| Inspection CPU moyenne / P95 (val) | 0,379 s / 0,651 s |
| Watermark PSNR / SSIM moyens (10 images val) | 47,20 dB / 0,9858 |
| Tests locaux | 40 réussis |

![Dashboard SOC](results/screenshots/08_soc_dashboard.png)

## Organisation

```text
configs/          Politique DLP
src/              OCR, entités, classification, risque, watermark, API
scripts/          Génération, entraînement, évaluations et démonstrations
monitoring/       Mapping Elasticsearch
results/metrics/  Résultats CSV et manifeste MLflow
results/screenshots/ Captures des expérimentations
tests/            Tests automatisés
.github/workflows/ CI et contrôles de sécurité
```

Les données, checkpoints, bases et secrets locaux sont ignorés par Git. Il faut régénérer les données et modèles avant le déploiement. Les captures du dépôt documentent l'expérience d'origine ; les scripts d'évaluation peuvent les remplacer lors d'une nouvelle exécution.

## 1. Installation (Linux / WSL2)

Prérequis : Python 3.12, Docker, Docker Compose, connexion réseau pour les dépendances et les poids préentraînés. Les commandes suivantes reprennent les versions épinglées du laboratoire.

```bash
git clone https://github.com/khalidiktib/multimedia-dlp.git
cd multimedia-dlp
sudo apt-get update
sudo apt-get install -y python3-venv tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng fonts-dejavu-core libgomp1
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu -r requirements.torch.txt
python -m pip install -r requirements.phase9.txt
python -m pip check
mkdir -p results/{metrics,screenshots,logs} models
```

## 2. Données et modèles

```bash
python -m scripts.generate_dataset
python -m scripts.preview_dataset
python -m scripts.evaluate_ocr
python -m scripts.train_classifier --epochs 8
python -m scripts.evaluate_screen_detector
python -m scripts.evaluate_policy
```

Les scripts d'évaluation historiques utilisent le split `val`. Le split `test` est réservé et n'est pas couvert par les résultats publiés ici. La séparation est réalisée par identifiant source.

## 3. Tatouage invisible

Créer une clé locale uniquement si elle n'existe pas. Ne jamais l'afficher ni la committer.

```bash
mkdir -p ~/.config/multimedia-dlp
chmod 700 ~/.config/multimedia-dlp
(umask 077; set -o noclobber; python -c 'import secrets; print(secrets.token_hex(32))' > ~/.config/multimedia-dlp/watermark.key)  # une seule fois
export DLP_WATERMARK_KEY="$(cat ~/.config/multimedia-dlp/watermark.key)"
python -m scripts.evaluate_watermark
```

![Robustesse du tatouage](results/screenshots/06_watermark_robustness.png)

La récupération authentifiée est de 100 % pour PNG, JPEG 90 et JPEG 50, 50 % pour JPEG 70 et resize 75 %, et 0 % après recadrage central ou photo simulée, sur dix images. Ces mesures ne constituent pas une garantie générale.

## 4. Démarrage de l'API

```bash
python -m scripts.init_phase7
set -a
source .env.phase7
set +a
export DLP_WATERMARK_KEY="$(cat ~/.config/multimedia-dlp/watermark.key)"
docker compose --env-file .env.phase7 -f compose.phase7.yaml up -d
```

PostgreSQL est exposé sur `127.0.0.1:5433`, MinIO sur `9000` (API) et `9001` (console). L'image MinIO tierce est épinglée par digest dans Compose ; elle comporte des vulnérabilités relevées par Trivy et ne doit pas être considérée comme validée pour la production.

Pour la démonstration locale (terminal 1) :

```bash
uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Terminal 2, depuis le projet, avec le venv et `.env.phase7` chargés :

```bash
python -m scripts.demo_api
```

Swagger : http://127.0.0.1:8000/docs. Les comptes `employee`, `contractor`, `analyst` utilisent les mots de passe générés localement. Ne pas les publier.

| Route | Fonction |
|---|---|
| GET /health | Disponibilité |
| POST /token | JWT |
| POST /inspect | Inspection image/PDF et décision |
| GET /exports/{event_id} | Export réservé au propriétaire |
| GET /audit | Audit analyste |
| POST /investigate | Extraction du watermark par analyste |

L'API limite les fichiers à 10 Mio, les images à 12 millions de pixels et les PDF à 5 pages. L'export est un PNG ou un ZIP de pages PNG. Les objets MinIO sont chiffrés par l'application (AES-256-GCM), distinctement du chiffrement natif des buckets.

## 5. SIEM

Une fois l'API initialisée et les événements d'audit créés :

```bash
python -m scripts.init_phase8
set -a
source .env.phase7
source .env.phase8
set +a
docker compose --env-file .env.phase8 -f compose.phase8.yaml up -d elasticsearch
# Vérifier qu'Elasticsearch est accessible avant de continuer.
python -m scripts.sync_siem --setup
docker compose --env-file .env.phase8 -f compose.phase8.yaml up -d kibana
python -m scripts.sync_siem
```

Kibana : http://127.0.0.1:5601. Se connecter avec `elastic` et le mot de passe local `DLP_ELASTIC_PASSWORD`. Dans Stack Management, créer la data view `Multimedia DLP Events` pour `dlp-events-v1`, champ temps `@timestamp`. Choisir une période couvrant les événements. Le dashboard et la règle d'alerte ont été configurés dans Kibana lors du laboratoire ; leurs captures sont fournies, pas leurs objets exportés.

Exemples KQL : `action: "BLOCK"`, `severity: "critical"`, `is_alert: true`.

## 6. MLflow et conteneurisation

```bash
python -m pip install mlflow==3.19.0
mkdir -p .mlflow
mlflow server --backend-store-uri sqlite:///.mlflow/mlflow.db --default-artifact-root "$(pwd)/.mlflow/artifacts" --host 127.0.0.1 --port 5000
```

Dans un autre terminal avec le venv activé :

```bash
python -m scripts.register_dlp_model
```

Le suivi MLflow rejoue les métriques de validation historiques ; le modèle reçoit l'alias `candidate`. Le service utilise le checkpoint local monté en lecture seule, non un chargement dynamique depuis MLflow.

Pour construire et démarrer l'API conteneurisée (avec les secrets locaux et la clé watermark exportés, phase 7 démarrée) :

```bash
docker compose --env-file .env.phase7 -f compose.phase7.yaml -f compose.phase9.yaml build api
docker compose --env-file .env.phase7 -f compose.phase7.yaml -f compose.phase9.yaml up -d --no-deps api
python -m scripts.check_container_api
```

API conteneurisée : http://127.0.0.1:8001/docs. Les deux API utilisent les mêmes services de stockage ; éviter les démos concurrentes pour conserver un audit lisible.

## 7. Tests et DevSecOps

```bash
python -m pytest tests/ -q
```

Le workflow GitHub Actions exécute tests, construction Docker, Bandit, pip-audit et Gitleaks. Le premier lancement observé a réussi les jobs `tests` et `secrets`, mais échoué sur `python-security`. Les audits locaux ont révélé 23 findings Bandit faibles après correction, un finding pip-audit résiduel pour Pillow (torch/torchvision CPU non audités), et des vulnérabilités HIGH/CRITICAL dans les images Docker. Ces résultats restent des limites du prototype, non des contrôles validés en totalité.

## Limites et suites

- Évaluation indépendante sur test et corpus réel diversifié.
- Amélioration OCR e-mail et robustesse du watermark aux transformations géométriques.
- TLS, correction des vulnérabilités, gestion centralisée et rotation des clés, isolation du traitement, limitation de débit.
- Versionnage DVC, promotion conditionnelle du modèle, surveillance de dérive et retour analyste.
- Automatisation de la synchronisation SIEM, export des objets Kibana, SBOM et signature des images.
- Définition d'une politique de conservation et d'accès proportionnée à l'objectif de sécurité.

## Équipe

Khalid IKTIB, Mohamed BOUKCIM, Ahmed ELGUERCH, Yassine AGOURAM, Zakaria MAMOURI, [sixième membre à compléter]. Encadrant : Pr. Ibn Elhaj.
