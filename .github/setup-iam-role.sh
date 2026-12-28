#!/usr/bin/env bash
# Setup AWS IAM role for GitHub Actions OIDC integration
# This enables secure, keyless authentication from GitHub Actions to AWS

set -euo pipefail

# Configuration
GITHUB_OWNER="${GITHUB_OWNER:-sivankumar86}"
GITHUB_REPO="${GITHUB_REPO:-tradingops}"
ROLE_NAME="tradingops-github-actions-role"
POLICY_NAME="tradingops-github-actions-policy"
REGION="${AWS_REGION:-ap-southeast-2}"

echo "Setting up IAM role for GitHub Actions OIDC"
echo "==========================================="
echo "GitHub Owner: $GITHUB_OWNER"
echo "GitHub Repo:  $GITHUB_REPO"
echo "Role Name:    $ROLE_NAME"
echo "Region:       $REGION"
echo

ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
echo "AWS Account ID: $ACCOUNT_ID"
echo

# Step 1: Create OIDC Provider for GitHub (if not exists)
echo "Step 1: Setting up GitHub OIDC provider..."
OIDC_PROVIDER_ARN="arn:aws:iam::${ACCOUNT_ID}:oidc-provider/token.actions.githubusercontent.com"

if aws iam get-open-id-connect-provider --open-id-connect-provider-arn "$OIDC_PROVIDER_ARN" 2>/dev/null; then
    echo "✓ GitHub OIDC provider already exists"
else
    echo "Creating GitHub OIDC provider..."
    aws iam create-open-id-connect-provider \
        --url "https://token.actions.githubusercontent.com" \
        --client-id-list "sts.amazonaws.com" \
        --thumbprint-list "6938fd4d98bab03faadb97b34396831e3780aea1" \
        --query 'OpenIDConnectProviderArn' \
        --output text
    echo "✓ GitHub OIDC provider created"
fi

# Step 2: Create IAM Role with trust relationship
echo
echo "Step 2: Creating IAM role with OIDC trust relationship..."

# Trust policy for GitHub OIDC
TRUST_POLICY=$(cat <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::${ACCOUNT_ID}:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
        },
        "StringLike": {
          "token.actions.githubusercontent.com:sub": "repo:${GITHUB_OWNER}/${GITHUB_REPO}:ref:refs/heads/main"
        }
      }
    }
  ]
}
EOF
)

if aws iam get-role --role-name "$ROLE_NAME" 2>/dev/null; then
    echo "Role already exists, updating trust policy..."
    aws iam update-assume-role-policy \
        --role-name "$ROLE_NAME" \
        --policy-document "$TRUST_POLICY"
    echo "✓ Trust policy updated"
else
    echo "Creating new role..."
    aws iam create-role \
        --role-name "$ROLE_NAME" \
        --assume-role-policy-document "$TRUST_POLICY" \
        --description "Role for GitHub Actions to deploy CloudFormation stacks"
    echo "✓ Role created"
fi

# Step 3: Attach permissions policy
echo
echo "Step 3: Attaching permissions policy..."

PERMISSIONS_POLICY=$(cat <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "CloudFormationAccess",
      "Effect": "Allow",
      "Action": [
        "cloudformation:CreateStack",
        "cloudformation:UpdateStack",
        "cloudformation:DescribeStacks",
        "cloudformation:ValidateTemplate",
        "cloudformation:DescribeStackEvents",
        "cloudformation:DescribeStackResource",
        "cloudformation:DescribeStackResources",
        "cloudformation:Package",
        "cloudformation:ListStackResources"
      ],
      "Resource": [
        "arn:aws:cloudformation:${REGION}:${ACCOUNT_ID}:stack/tradingops*/*"
      ]
    },
    {
      "Sid": "IAMAccess",
      "Effect": "Allow",
      "Action": [
        "iam:PassRole",
        "iam:GetRole",
        "iam:CreateRole",
        "iam:PutRolePolicy",
        "iam:GetRolePolicy"
      ],
      "Resource": [
        "arn:aws:iam::${ACCOUNT_ID}:role/tradingops*"
      ]
    },
    {
      "Sid": "LambdaAccess",
      "Effect": "Allow",
      "Action": [
        "lambda:CreateFunction",
        "lambda:UpdateFunction",
        "lambda:UpdateFunctionCode",
        "lambda:GetFunction",
        "lambda:InvokeFunction",
        "lambda:DeleteFunction",
        "lambda:AddPermission",
        "lambda:RemovePermission",
        "lambda:ListFunctions"
      ],
      "Resource": [
        "arn:aws:lambda:${REGION}:${ACCOUNT_ID}:function:tradingops*"
      ]
    },
    {
      "Sid": "SESAccess",
      "Effect": "Allow",
      "Action": [
        "ses:SendEmail",
        "ses:SendRawEmail",
        "ses:GetAccountSendingEnabled"
      ],
      "Resource": "*"
    },
    {
      "Sid": "S3Access",
      "Effect": "Allow",
      "Action": [
        "s3:CreateBucket",
        "s3:HeadBucket",
        "s3:PutObject",
        "s3:GetObject",
        "s3:ListBucket"
      ],
      "Resource": [
        "arn:aws:s3:::tradingops-cfn-artifacts-*",
        "arn:aws:s3:::tradingops-cfn-artifacts-*/*"
      ]
    },
    {
      "Sid": "EventBridgeAccess",
      "Effect": "Allow",
      "Action": [
        "scheduler:CreateSchedule",
        "scheduler:UpdateSchedule",
        "scheduler:DeleteSchedule",
        "scheduler:GetSchedule"
      ],
      "Resource": [
        "arn:aws:scheduler:${REGION}:${ACCOUNT_ID}:schedule/tradingops*"
      ]
    },
    {
      "Sid": "DynamoDBAccess",
      "Effect": "Allow",
      "Action": [
        "dynamodb:CreateTable",
        "dynamodb:DescribeTable",
        "dynamodb:UpdateTable",
        "dynamodb:DeleteTable"
      ],
      "Resource": [
        "arn:aws:dynamodb:${REGION}:${ACCOUNT_ID}:table/tradingops*"
      ]
    },
    {
      "Sid": "LogsAccess",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:DescribeLogGroups",
        "logs:DeleteLogGroup"
      ],
      "Resource": [
        "arn:aws:logs:${REGION}:${ACCOUNT_ID}:log-group:/aws/lambda/tradingops*"
      ]
    },
    {
      "Sid": "CloudWatchAccess",
      "Effect": "Allow",
      "Action": [
        "cloudwatch:DescribeAlarms",
        "cloudwatch:PutMetricAlarm"
      ],
      "Resource": "*"
    }
  ]
}
EOF
)

# Check if policy already exists and delete it
if aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name "$POLICY_NAME" 2>/dev/null; then
    echo "Removing existing policy..."
    aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name "$POLICY_NAME"
fi

# Attach policy
aws iam put-role-policy \
    --role-name "$ROLE_NAME" \
    --policy-name "$POLICY_NAME" \
    --policy-document "$PERMISSIONS_POLICY"
echo "✓ Permissions policy attached"

# Step 4: Output role ARN
echo
echo "✓ Setup complete!"
echo "==========================================="
ROLE_ARN=$(aws iam get-role --role-name "$ROLE_NAME" --query 'Role.Arn' --output text)
echo "Role ARN: $ROLE_ARN"
echo
echo "Next steps:"
echo "1. Add the following GitHub Secrets to your repository:"
echo "   - AWS_ROLE_ARN=$ROLE_ARN"
echo "   - SAMCO_API_KEY=<your samco api key>"
echo "   - SAMCO_API_SECRET=<your samco api secret>"
echo "   - ALPHAVANTAGE_API_KEY=<your alphavantage api key>"
echo "   - SES_TO_EMAIL=<recipient email>"
echo "   - ALERT_EMAIL=<alert email or leave blank>"
echo
echo "2. GitHub Secrets can be added via:"
echo "   - GitHub UI: Settings → Secrets and variables → Actions"
echo "   - Or using: gh secret set SECRET_NAME --body 'secret_value'"
echo
