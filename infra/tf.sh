#!/usr/bin/env bash
# Runs terraform as the PERSONAL Google account only, and refuses to run as anyone else.
# Usage: ./tf.sh init | plan | apply | destroy ...
set -euo pipefail

ACCOUNT="umerfat@gmail.com"
export CLOUDSDK_ACTIVE_CONFIG_NAME=personal

active="$(gcloud config get account 2>/dev/null)"
if [ "$active" != "$ACCOUNT" ]; then
  echo "Refusing to run: gcloud account is '$active', expected '$ACCOUNT'." >&2
  exit 1
fi

# Never fall back to the work Application Default Credentials.
unset GOOGLE_APPLICATION_CREDENTIALS GOOGLE_CREDENTIALS GOOGLE_CLOUD_PROJECT GOOGLE_PROJECT
GOOGLE_OAUTH_ACCESS_TOKEN="$(gcloud auth print-access-token --account="$ACCOUNT")"
export GOOGLE_OAUTH_ACCESS_TOKEN

# Keep Terraform's working files (provider binaries ~100 MB) out of OneDrive.
export TF_DATA_DIR="$HOME/.terraform-data/secure-chat"
export TF_PLUGIN_CACHE_DIR="$HOME/.terraform-data/plugin-cache"
mkdir -p "$TF_DATA_DIR" "$TF_PLUGIN_CACHE_DIR"

cd "$(dirname "$0")"
exec terraform "$@"
