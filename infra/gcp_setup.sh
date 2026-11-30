#!/usr/bin/env bash
# One-time Google Cloud setup for ShotSpot. Safe to run again.
#
#   GCP_PROJECT=my-project BUDGET="1000 INR" ./infra/gcp_setup.sh
#
# Creates, with least privilege:
#   - Artifact Registry repo "shotspot" for API images
#   - private bucket <project>-shotspot-bundles for model bundles
#   - runtime service account: can read TWO secrets (the Supabase service key and
#     the Groq key for /ask), nothing else
#   - deploy service account, usable ONLY by GitHub Actions on
#     Anushkajoshii/shotspot's main branch, through Workload Identity
#     Federation. No key file is ever created.
#   - weekly pipeline service account: its own private bucket and three
#     secrets (Supabase DB URL, TMDB, Groq), main branch only
#   - a monthly budget with email alerts at 50%, 90% and 100%
set -euo pipefail

: "${GCP_PROJECT:?Set GCP_PROJECT}"
REGION="${GCP_REGION:-asia-south1}"
REPO="${GITHUB_REPO:-Anushkajoshii/shotspot}"
BUDGET="${BUDGET:-}"
BUCKET="${GCP_BUNDLES_BUCKET:-${GCP_PROJECT}-shotspot-bundles}"
RUNTIME_SA="shotspot-api@${GCP_PROJECT}.iam.gserviceaccount.com"
DEPLOY_SA="shotspot-deployer@${GCP_PROJECT}.iam.gserviceaccount.com"
POOL="github"
PROVIDER="shotspot-repo"

gcloud config set project "$GCP_PROJECT" >/dev/null

# New service accounts take a minute to be visible everywhere in Google Cloud,
# so permission changes are retried for up to ~2 minutes.
retry() {
  for i in 1 2 3 4 5 6 7 8; do
    if "$@" >/dev/null 2>&1; then return 0; fi
    sleep 15
  done
  "$@"  # last try shows the error
}
PROJECT_NUMBER=$(gcloud projects describe "$GCP_PROJECT" --format='value(projectNumber)')

echo "1/6 Turning on the services we use"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  iamcredentials.googleapis.com sts.googleapis.com storage.googleapis.com \
  billingbudgets.googleapis.com cloudresourcemanager.googleapis.com secretmanager.googleapis.com --quiet

echo "2/6 Image registry and bundles bucket"
gcloud artifacts repositories describe shotspot --location "$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create shotspot --location "$REGION" \
    --repository-format docker --description "ShotSpot API images"
# Keep only the 5 newest images, so storage stays inside the free 0.5 GB.
POLICY=$(mktemp)
cat > "$POLICY" <<'JSON'
[{"name": "keep-5-newest", "action": {"type": "Keep"}, "mostRecentVersions": {"keepCount": 5}},
 {"name": "delete-old", "action": {"type": "Delete"}, "condition": {"olderThan": "1d"}}]
JSON
gcloud artifacts repositories set-cleanup-policies shotspot --location "$REGION" \
  --policy "$POLICY" --no-dry-run --quiet >/dev/null
rm -f "$POLICY"
gcloud storage buckets describe "gs://$BUCKET" >/dev/null 2>&1 || \
  gcloud storage buckets create "gs://$BUCKET" --location "$REGION" \
    --uniform-bucket-level-access --public-access-prevention

echo "3/6 Service accounts"
gcloud iam service-accounts describe "$RUNTIME_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create shotspot-api --display-name "ShotSpot API (runtime)"
gcloud iam service-accounts describe "$DEPLOY_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create shotspot-deployer --display-name "ShotSpot deployer (GitHub Actions)"

echo "4/6 Deployer permissions (only what a deploy needs)"
retry gcloud projects add-iam-policy-binding "$GCP_PROJECT" --member "serviceAccount:$DEPLOY_SA" \
  --role roles/run.developer --condition None --quiet >/dev/null
retry gcloud artifacts repositories add-iam-policy-binding shotspot --location "$REGION" \
  --member "serviceAccount:$DEPLOY_SA" --role roles/artifactregistry.writer --quiet >/dev/null
retry gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member "serviceAccount:$DEPLOY_SA" --role roles/storage.objectViewer --quiet >/dev/null
retry gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" \
  --member "serviceAccount:$DEPLOY_SA" --role roles/iam.serviceAccountUser --quiet >/dev/null

echo "   Secret for the Supabase service key (value is added separately: make gcp-secrets)"
gcloud secrets describe shotspot-supabase-service-key >/dev/null 2>&1 || \
  gcloud secrets create shotspot-supabase-service-key --replication-policy automatic >/dev/null
retry gcloud secrets add-iam-policy-binding shotspot-supabase-service-key \
  --member "serviceAccount:$RUNTIME_SA" --role roles/secretmanager.secretAccessor --quiet >/dev/null

echo "   Secret for the Groq key that /ask uses (value: make gcp-secrets)"
gcloud secrets describe shotspot-api-groq-key >/dev/null 2>&1 || \
  gcloud secrets create shotspot-api-groq-key --replication-policy automatic >/dev/null
retry gcloud secrets add-iam-policy-binding shotspot-api-groq-key \
  --member "serviceAccount:$RUNTIME_SA" --role roles/secretmanager.secretAccessor --quiet >/dev/null

echo "5/6 Keyless GitHub access (Workload Identity Federation)"
gcloud iam workload-identity-pools describe "$POOL" --location global >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools create "$POOL" --location global --display-name "GitHub Actions"
gcloud iam workload-identity-pools providers describe "$PROVIDER" --location global \
  --workload-identity-pool "$POOL" >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location global \
    --workload-identity-pool "$POOL" --display-name "ShotSpot repo, main only" \
    --issuer-uri "https://token.actions.githubusercontent.com" \
    --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition "assertion.repository == '${REPO}' && assertion.ref == 'refs/heads/main'"
retry gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --role roles/iam.workloadIdentityUser --quiet \
  --member "principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/attribute.repository/${REPO}" >/dev/null

echo "   Public Cloud Run service (placeholder until the first deploy replaces it)"
if ! gcloud run services describe shotspot-api --region "$REGION" >/dev/null 2>&1; then
  gcloud run deploy shotspot-api --region "$REGION" --image us-docker.pkg.dev/cloudrun/container/hello \
    --service-account "$RUNTIME_SA" --allow-unauthenticated --min-instances 0 --max-instances 1 --quiet >/dev/null
fi
# Anyone may call the API (it's a public website's backend); deploys can't change this.
retry gcloud run services add-iam-policy-binding shotspot-api --region "$REGION" \
  --member allUsers --role roles/run.invoker --quiet >/dev/null

echo "   Read-only CI identity for the smoke eval (separate pool: can never deploy)"
CI_POOL="github-ci"
CI_PROVIDER="shotspot-ci"
CI_SA="shotspot-ci-reader@${GCP_PROJECT}.iam.gserviceaccount.com"
gcloud iam service-accounts describe "$CI_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create shotspot-ci-reader --display-name "ShotSpot CI (read bundles only)"
retry gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member "serviceAccount:$CI_SA" --role roles/storage.objectViewer --quiet
# A separate pool, so pull-request tokens can never be used for the deployer,
# whose access is granted to the main-branch-only pool above.
gcloud iam workload-identity-pools describe "$CI_POOL" --location global >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools create "$CI_POOL" --location global --display-name "GitHub CI (read-only)"
gcloud iam workload-identity-pools providers describe "$CI_PROVIDER" --location global \
  --workload-identity-pool "$CI_POOL" >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools providers create-oidc "$CI_PROVIDER" --location global \
    --workload-identity-pool "$CI_POOL" --display-name "ShotSpot CI read-only" \
    --issuer-uri "https://token.actions.githubusercontent.com" \
    --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository" \
    --attribute-condition "assertion.repository == '${REPO}'"
retry gcloud iam service-accounts add-iam-policy-binding "$CI_SA" \
  --role roles/iam.workloadIdentityUser --quiet \
  --member "principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${CI_POOL}/attribute.repository/${REPO}"

echo "   Weekly pipeline identity (main branch only): its own bucket and three secrets, nothing else"
WEEKLY_SA="shotspot-weekly@${GCP_PROJECT}.iam.gserviceaccount.com"
PIPE_BUCKET="${GCP_PIPELINE_BUCKET:-${GCP_PROJECT}-shotspot-pipeline}"
gcloud iam service-accounts describe "$WEEKLY_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create shotspot-weekly --display-name "ShotSpot weekly pipeline"
gcloud storage buckets describe "gs://$PIPE_BUCKET" >/dev/null 2>&1 || \
  gcloud storage buckets create "gs://$PIPE_BUCKET" --location "$REGION" \
    --uniform-bucket-level-access --public-access-prevention
# Reads and writes its own working files; reads (never writes) the live bundle's catalogue.
retry gcloud storage buckets add-iam-policy-binding "gs://$PIPE_BUCKET" \
  --member "serviceAccount:$WEEKLY_SA" --role roles/storage.objectAdmin --quiet
retry gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member "serviceAccount:$WEEKLY_SA" --role roles/storage.objectViewer --quiet
for SECRET in shotspot-weekly-db-url shotspot-weekly-tmdb-token shotspot-weekly-groq-key; do
  gcloud secrets describe "$SECRET" >/dev/null 2>&1 || \
    gcloud secrets create "$SECRET" --replication-policy automatic >/dev/null
  retry gcloud secrets add-iam-policy-binding "$SECRET" \
    --member "serviceAccount:$WEEKLY_SA" --role roles/secretmanager.secretAccessor --quiet
done
# Same main-branch-only pool as the deployer: pull requests can never use it.
retry gcloud iam service-accounts add-iam-policy-binding "$WEEKLY_SA" \
  --role roles/iam.workloadIdentityUser --quiet \
  --member "principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/attribute.repository/${REPO}"
echo "   Put the weekly keys in Secret Manager with: make gcp-weekly-secrets"

echo "6/6 Budget alert (${BUDGET} a month)"
BILLING=$(gcloud billing projects describe "$GCP_PROJECT" --format='value(billingAccountName)' | sed 's#billingAccounts/##')
if [ -z "$BILLING" ]; then
  echo "  No billing account linked to this project yet; link one in the console and run this again."
elif gcloud billing budgets list --billing-account "$BILLING" --format='value(displayName)' 2>/dev/null | grep -qx "ShotSpot monthly"; then
  echo "  Budget already exists."
else
  if [ -z "$BUDGET" ]; then  # match the billing account's currency
    CUR=$(gcloud billing accounts describe "$BILLING" --format='value(currencyCode)')
    case "$CUR" in INR) BUDGET="1000INR" ;; USD) BUDGET="12USD" ;; EUR) BUDGET="11EUR" ;; *) BUDGET="12$CUR" ;; esac
  fi
  gcloud billing budgets create --billing-account "$BILLING" --display-name "ShotSpot monthly" \
    --budget-amount "${BUDGET// /}" --filter-projects "projects/${GCP_PROJECT}" \
    --threshold-rule percent=0.5 --threshold-rule percent=0.9 --threshold-rule percent=1.0 >/dev/null
  echo "  Budget created: emails go to the billing account's admins."
fi

cat <<OUT

Done. These are NOT secrets (they only work from your repo's main branch).
Set them as GitHub repository variables:

  gh variable set GCP_PROJECT --body "$GCP_PROJECT"
  gh variable set GCP_REGION --body "$REGION"
  gh variable set GCP_WIF_PROVIDER --body "projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/providers/${PROVIDER}"
  gh variable set GCP_DEPLOY_SA --body "$DEPLOY_SA"
  gh variable set GCP_RUNTIME_SA --body "$RUNTIME_SA"
  gh variable set GCP_CI_WIF_PROVIDER --body "projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${CI_POOL}/providers/${CI_PROVIDER}"
  gh variable set GCP_CI_READER_SA --body "$CI_SA"
  gh variable set GCP_WEEKLY_SA --body "$WEEKLY_SA"
  gh variable set GCP_PIPELINE_BUCKET --body "$PIPE_BUCKET"
OUT
