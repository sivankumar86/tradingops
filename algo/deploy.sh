#!/usr/bin/env bash
# Build and deploy the paper-trading Lambda + DynamoDB + EventBridge schedule.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
TEMPLATE="$SCRIPT_DIR/template.yaml"
PACKAGED_TEMPLATE="$SCRIPT_DIR/packaged.yaml"
BUILD_DIR="$SCRIPT_DIR/.build/lambda"

REGION="${AWS_REGION:-ap-southeast-2}"
STACK_NAME="${STACK_NAME:-tradingops-paper}"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required: https://docs.astral.sh/uv/" >&2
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
read -rp "Alert email(s), comma-separated (blank = no email): " ALERT_EMAIL
read -rp "SES region [ap-southeast-2]: " SES_REGION; SES_REGION="${SES_REGION:-ap-southeast-2}"
read -rp "SES from email [tradingops@anaithum.com]: " SES_FROM_EMAIL; SES_FROM_EMAIL="${SES_FROM_EMAIL:-tradingops@anaithum.com}"
read -rp "SES verified identity domain [anaithum.com]: " SES_IDENTITY_DOMAIN; SES_IDENTITY_DOMAIN="${SES_IDENTITY_DOMAIN:-anaithum.com}"
read -rp "SES configuration set [my-first-configuration-set]: " SES_CONFIGURATION_SET; SES_CONFIGURATION_SET="${SES_CONFIGURATION_SET:-my-first-configuration-set}"
read -rp "Paper capital INR [50000]: " PAPER_CAPITAL; PAPER_CAPITAL="${PAPER_CAPITAL:-50000}"
read -rp "Signal map [NIFTY 50:NIFTYBEES,NIFTY BANK:BANKBEES]: " SIGNAL_MAP; SIGNAL_MAP="${SIGNAL_MAP:-NIFTY 50:NIFTYBEES,NIFTY BANK:BANKBEES}"
read -rp "Option strategies [iron_condor,naked_put,naked_call]: " OPTION_STRATEGIES; OPTION_STRATEGIES="${OPTION_STRATEGIES:-iron_condor,naked_put,naked_call}"
read -rp "RSI oversold threshold [25.0]: " RSI_OVERSOLD_THRESHOLD; RSI_OVERSOLD_THRESHOLD="${RSI_OVERSOLD_THRESHOLD:-25.0}"
read -rp "RSI overbought threshold [75.0]: " RSI_OVERBOUGHT_THRESHOLD; RSI_OVERBOUGHT_THRESHOLD="${RSI_OVERBOUGHT_THRESHOLD:-75.0}"

if ! aws s3api head-bucket --bucket "$ARTIFACT_BUCKET" --region "$REGION" 2>/dev/null; then
  echo "Creating artifact bucket $ARTIFACT_BUCKET ..."
  aws s3 mb "s3://$ARTIFACT_BUCKET" --region "$REGION"
fi

if ! uv python find 3.12 >/dev/null 2>&1; then
  uv python install 3.12
fi

echo "Building paper-trading Lambda package ..."
rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"
uv pip install \
  --python 3.12 \
  --python-platform x86_64-manylinux_2_28 \
  --target "$BUILD_DIR" \
  -r "$SCRIPT_DIR/requirements.txt" >/dev/null

cp "$ROOT_DIR/indicators/technical.py" \
   "$ROOT_DIR/indicators/signals.py" \
   "$BUILD_DIR/"
# Copy all algo .py files including new utilities and strategies
cp "$SCRIPT_DIR"/*.py "$BUILD_DIR/"

echo "Packaging CloudFormation template ..."
aws cloudformation package \
  --template-file "$TEMPLATE" \
  --s3-bucket "$ARTIFACT_BUCKET" \
  --s3-prefix "tradingops-paper/artifacts" \
  --output-template-file "$PACKAGED_TEMPLATE" \
  --region "$REGION"

OVERRIDES=(
  "SamcoApiKey=$SAMCO_API_KEY"
  "SamcoApiSecret=$SAMCO_API_SECRET"
  "AlertEmail=$ALERT_EMAIL"
  "SesFromEmail=$SES_FROM_EMAIL"
  "SesRegion=$SES_REGION"
  "SesIdentityDomain=$SES_IDENTITY_DOMAIN"
  "SesConfigurationSet=$SES_CONFIGURATION_SET"
  "PaperCapital=$PAPER_CAPITAL"
  "SignalMap=$SIGNAL_MAP"
  "OptionStrategies=$OPTION_STRATEGIES"
  "RsiOversoldThreshold=$RSI_OVERSOLD_THRESHOLD"
  "RsiOverboughtThreshold=$RSI_OVERBOUGHT_THRESHOLD"
)

echo "Deploying paper-trading stack ..."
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