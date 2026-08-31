# GCP Deployment Log

## Prerequisites
​```bash
brew install --cask google-cloud-sdk
gcloud init
gcloud auth login


## 2. Create Cloud SQL (Postgres) instead of the StatefulSet
​```bash
gcloud sql instances create aeroops-db --database-version=POSTGRES_16 \
  --tier=db-f1-micro --region=europe-west1
gcloud sql databases create aeroops --instance=aeroops-db
gcloud sql users create aeroops --instance=aeroops-db --password=CHANGE_ME


## 4. Apply k8s manifests (update image references first)
​```bash
kubectl apply -f k8s/

Note the external IP from the ingress/load balancer, screenshot it, then:
​```bash
gcloud container clusters delete aeroops-cluster --zone=europe-west1-b