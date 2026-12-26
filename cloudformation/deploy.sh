#!/usr/bin/env bash
# Build and deploy the tradingops Lambda + EventBridge Scheduler via CloudFormation.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
TEMPLATE="$SCRIPT_DIR/template.yaml"
PACKAGED_TEMPLATE="$SCRIPT_DIR/packaged.yaml"
BUILD_DIR="$SCRIPT_DIR/.build/lambda"

REGION="${AWS_REGION:-ap-southeast-2}"
STACK_NAME="${STACK_NAME:-tradingops}"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required to build Lambda dependencies. Install it from https://docs.astral.sh/uv/" >&2
  exit 1
fi
if ! command -v aws >/dev/null 2>&1; then
  echo "AWS CLI v2 is required." >&2
  exit 1
fi

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
ARTIFACT_BUCKET="${ARTIFACT_BUCKET:-tradingops-cfn-artifacts-${ACCOUNT_ID}-${REGION}}"

echo "Stack:   $STACK_NAME"
echo "Region:  $REGION"
echo "Bucket:  $ARTIFACT_BUCKET"
echo

read -rsp "Samco API key: " SAMCO_API_KEY; echo
read -rsp "Samco API secret: " SAMCO_API_SECRET; echo
if [[ -z "$SAMCO_API_KEY" || -z "$SAMCO_API_SECRET" ]]; then
  echo "Samco API key and secret are required." >&2
  exit 1
fi
read -rsp "AlphaVantage API key: " ALPHAVANTAGE_API_KEY; echo
read -rp "SES region [ap-southeast-2]: " SES_REGION; SES_REGION="${SES_REGION:-ap-southeast-2}"
read -rp "SES from email [tradingops@anaithum.com]: " SES_FROM_EMAIL; SES_FROM_EMAIL="${SES_FROM_EMAIL:-tradingops@anaithum.com}"
read -rp "SES to email(s): " SES_TO_EMAIL
read -rp "SES verified identity domain [anaithum.com]: " SES_IDENTITY_DOMAIN; SES_IDENTITY_DOMAIN="${SES_IDENTITY_DOMAIN:-anaithum.com}"

if [[ -z "$ALPHAVANTAGE_API_KEY" || -z "$SES_TO_EMAIL" ]]; then
  echo "AlphaVantage API key and SES recipient email are required." >&2
  exit 1
fi

if ! aws s3api head-bucket --bucket "$ARTIFACT_BUCKET" --region "$REGION" 2>/dev/null; then
  echo "Creating artifact bucket $ARTIFACT_BUCKET ..."
  aws s3 mb "s3://$ARTIFACT_BUCKET" --region "$REGION"
fi

if ! uv python find 3.12 >/dev/null 2>&1; then
  uv python install 3.12
fi

echo "Building Lambda package for Python 3.12 / Linux x86_64 ..."
rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"
uv pip install \
  --python 3.12 \
  --python-platform x86_64-manylinux_2_28 \
  --target "$BUILD_DIR" \
  -r "$ROOT_DIR/requirements.txt"

cp "$ROOT_DIR/indicators/main.py" \
   "$ROOT_DIR/indicators/technical.py" \
   "$ROOT_DIR/indicators/alphavantage_usa.py" \
   "$ROOT_DIR/indicators/samco_ops.py" \
   "$ROOT_DIR/indicators/events.py" \
   "$ROOT_DIR/indicators/signals.py" \
   "$BUILD_DIR/"
cp "$SCRIPT_DIR/lambda_handler.py" "$BUILD_DIR/"

echo "Packaging CloudFormation template ..."
aws cloudformation package \
  --template-file "$TEMPLATE" \
  --s3-bucket "$ARTIFACT_BUCKET" \
  --s3-prefix "tradingops/artifacts" \
  --output-template-file "$PACKAGED_TEMPLATE" \
  --region "$REGION"

OVERRIDES=(
  "SamcoApiKey=$SAMCO_API_KEY"
  "SamcoApiSecret=$SAMCO_API_SECRET"
  "SesRegion=$SES_REGION"
  "SesFromEmail=$SES_FROM_EMAIL"
  "SesToEmail=$SES_TO_EMAIL"
  "SesIdentityDomain=$SES_IDENTITY_DOMAIN"
  "AlphaVantageApiKey=$ALPHAVANTAGE_API_KEY"
)

echo "Deploying CloudFormation stack ..."
aws cloudformation deploy \
  --template-file "$PACKAGED_TEMPLATE" \
  --stack-name "$STACK_NAME" \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
  --region "$REGION" \
  --parameter-overrides "${OVERRIDES[@]}"

aws cloudformation describe-stacks \
  --stack-name "$STACK_NAME" \
  --region "$REGION" \
  --query 'Stacks[0].Outputs' \
  --output table