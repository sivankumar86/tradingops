# GitHub Actions Deployment Setup

This document explains how to set up GitHub Actions for automated CloudFormation deployments with AWS IAM OIDC integration.

## Overview

The workflow automatically deploys CloudFormation stacks when changes are pushed to:
- **Indicators**: Changes to `indicators/` directory → Redeploys the main trading analysis Lambda
- **Algo**: Changes to `algo/` directory → Redeploys the paper trading Lambda and DynamoDB stack

## Prerequisites

- AWS Account with appropriate permissions
- GitHub Repository
- AWS CLI v2 installed locally

## Setup Steps

### 1. Run the IAM Role Setup Script

```bash
# From the repository root
GITHUB_OWNER=sivankumar86 GITHUB_REPO=tradingops ./setup-iam-role.sh
```

This script will:
- Create an OIDC provider for GitHub Actions
- Create an IAM role with the necessary trust policy
- Attach permissions for CloudFormation, Lambda, S3, IAM, etc.
- Output the role ARN

**Note**: The trust policy is restricted to the `main` branch of your repository.

### 2. Add GitHub Secrets

Add the following secrets to your GitHub repository (Settings → Secrets and variables → Actions):

| Secret Name | Description | Example |
|------------|-------------|---------|
| `AWS_ROLE_ARN` | The role ARN from Step 1 | `arn:aws:iam::123456789:role/tradingops-github-actions-role` |
| `SAMCO_API_KEY` | Samco OAuth API key | `6def95b95d8975e...` |
| `SAMCO_API_SECRET` | Samco OAuth API secret | `547dd3201d9f1b4e...` |
| `ALPHAVANTAGE_API_KEY` | AlphaVantage API key | `demo` or your actual key |
| `SES_TO_EMAIL` | Email recipient(s) for reports | `user@example.com` |
| `ALERT_EMAIL` | (Optional) Email for alerts | Leave blank or set to email address |

#### Using GitHub CLI

If you have the `gh` CLI installed, you can set secrets like this:

```bash
gh secret set AWS_ROLE_ARN --body "arn:aws:iam::123456789:role/tradingops-github-actions-role"
gh secret set SAMCO_API_KEY --body "your-samco-api-key"
gh secret set SAMCO_API_SECRET --body "your-samco-api-secret"
gh secret set ALPHAVANTAGE_API_KEY --body "your-alphavantage-key"
gh secret set SES_TO_EMAIL --body "user@example.com"
```

### 3. Workflow Triggers

The workflow is triggered on:
- **Push to main branch**
- **Changes to**: `indicators/**`, `algo/**`, `cloudformation/**`, `requirements.txt`, or workflow itself

### 4. Manual Trigger (Optional)

To trigger the workflow manually:

1. Go to GitHub → Actions → "Deploy CloudFormation Stacks"
2. Click "Run workflow"

## Workflow Details

### Change Detection

The workflow automatically detects which stacks need deployment:

```bash
# Detects changes in indicators directory or requirements.txt
if git diff HEAD~1 HEAD --name-only | grep -qE '^indicators/|^requirements.txt'; then
  DEPLOY_INDICATORS=true
fi

# Detects changes in algo directory or requirements.txt
if git diff HEAD~1 HEAD --name-only | grep -qE '^algo/|^requirements.txt'; then
  DEPLOY_ALGO=true
fi
```

### Parallel Jobs

- `deploy-indicators`: Runs CloudFormation deploy for `cloudformation/template.yaml`
- `deploy-algo`: Runs CloudFormation deploy for `algo/template.yaml`

Both jobs:
1. Configure AWS credentials using OIDC
2. Set up Python 3.12 and uv
3. Run the respective `deploy.sh` script
4. Invoke the Lambda function to test

## Security Considerations

✅ **Secure Authentication**
- Uses AWS IAM OIDC (no long-lived credentials)
- Credentials are only valid for this repository
- Trust policy restricted to `main` branch

✅ **Least Privilege Access**
- Permissions are scoped to `tradingops*` resources
- Limited to `ap-southeast-2` region
- Specific CloudFormation stack names allowed

✅ **Secret Management**
- API keys stored as GitHub Secrets (encrypted)
- Secrets not logged in workflow output
- Rotated periodically as needed

## Troubleshooting

### "AccessDenied" Error

1. Verify the `AWS_ROLE_ARN` secret is set correctly
2. Check that the IAM role was created with the right trust policy
3. Confirm the role has the necessary permissions

```bash
# Check role trust policy
aws iam get-role --role-name tradingops-github-actions-role
aws iam get-role-policy --role-name tradingops-github-actions-role --policy-name tradingops-github-actions-policy
```

### Workflow Not Triggered

1. Check the branch is `main`
2. Verify files changed match the trigger paths
3. Check workflow logs in GitHub Actions

### Lambda Invocation Fails

1. Check CloudFormation stack was created successfully
2. Verify Lambda function exists: `aws lambda get-function --function-name tradingops-tradingops`
3. Check Lambda logs: `aws logs tail /aws/lambda/tradingops-tradingops --follow`

## Updating the Workflow

To modify the deployment workflow, edit `.github/workflows/deploy.yml` and push to main. The workflow itself is triggered on changes.

## Manual Deployment (Without GitHub Actions)

If needed, you can still deploy manually:

```bash
# For indicators
cd cloudformation
./deploy.sh

# For algo
cd ../algo
./deploy.sh
```

Both scripts will prompt for required parameters interactively.
