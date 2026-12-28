# GitHub Secrets Setup Guide

The IAM role has been created successfully. Now you need to add GitHub Secrets to enable the workflow.

## Role Information

✅ **IAM Role Created**: `tradingops-github-actions-role`
- **Role ARN**: `arn:aws:iam::640721114561:role/tradingops-github-actions-role`
- **Account ID**: `640721114561`
- **Region**: `ap-southeast-2`

## Required GitHub Secrets

Add these secrets to your GitHub repository: https://github.com/sivankumar86/tradingops/settings/secrets/actions

### Method 1: Web UI (Recommended)

1. Go to: https://github.com/sivankumar86/tradingops/settings/secrets/actions
2. Click "New repository secret"
3. For each secret below, enter the **Name** and **Value**, then click "Add secret"

### Secrets to Add

### GitHub Secrets (Sensitive - Encrypted)

| Name | Value | Required |
|------|-------|----------|
| `SAMCO_API_KEY` | (Your Samco OAuth API key - keep confidential!) | ✅ Yes |
| `SAMCO_API_SECRET` | (Your Samco OAuth API secret - keep confidential!) | ✅ Yes |
| `ALPHAVANTAGE_API_KEY` | (Your AlphaVantage key or `demo`) | ✅ Yes |
| `ALERT_EMAIL` | (Optional alert email) | ⭕ No |

### GitHub Variables (Non-Sensitive Configuration)

Go to: https://github.com/sivankumar86/tradingops/settings/variables/actions

| Name | Value | Required |
|------|-------|----------|
| `AWS_ROLE_ARN` | `arn:aws:iam::640721114561:role/tradingops-github-actions-role` | ✅ Yes |
| `STACK_NAME` | `tradingops` | ✅ Yes |
| `STACK_NAME_ALGO` | `tradingops-paper` | ✅ Yes |
| `SES_REGION` | `ap-southeast-2` | ✅ Yes |
| `SES_FROM_EMAIL` | `tradingops@anaithum.com` | ✅ Yes |
| `SES_TO_EMAIL` | `lakhshi@anaithum.com` | ✅ Yes |
| `SES_IDENTITY_DOMAIN` | `anaithum.com` | ✅ Yes |
| `SES_CONFIGURATION_SET` | `my-first-configuration-set` | ✅ Yes |

**Hardcoded (Part of code, not variables):**
- `SIGNAL_MAP` = `NIFTY 50:NIFTYBEES,NIFTY BANK:BANKBEES`
- `OPTION_STRATEGIES` = `iron_condor,naked_put,naked_call`

### Method 2: GitHub CLI

If you have `gh` CLI installed:

```bash
# Install gh if needed: https://cli.github.com/
gh secret set SAMCO_API_KEY --body "<your-samco-api-key>"
gh secret set SAMCO_API_SECRET --body "<your-samco-api-secret>"
gh secret set ALPHAVANTAGE_API_KEY --body "<your-alphavantage-key>"
gh secret set SES_TO_EMAIL --body "<your-email@example.com>"
```

## Testing the Workflow

Once secrets are added, the workflow will:

1. **Trigger automatically** when you push changes to `main` branch that affect:
   - `indicators/` directory → Deploys indicators stack
   - `algo/` directory → Deploys algo stack
   - `cloudformation/` directory → Deploys indicators stack
   - `requirements.txt` → Deploys both stacks

2. **View workflow runs**: https://github.com/sivankumar86/tradingops/actions/workflows/deploy.yml

3. **Manual trigger** (optional):
   - Go to Actions tab
   - Select "Deploy CloudFormation Stacks"
   - Click "Run workflow"

## Example: Test Deployment

To test the setup without changing code:

```bash
# Make a small change to indicators
echo "# test" >> indicators/main.py

# Commit and push
git add indicators/main.py
git commit -m "Test CI/CD workflow"
git push

# Watch the workflow run at:
# https://github.com/sivankumar86/tradingops/actions
```

## Troubleshooting

### "Resource not found" error
- Ensure all 5 secrets are set (AWS_ROLE_ARN, SAMCO_API_KEY, SAMCO_API_SECRET, ALPHAVANTAGE_API_KEY, SES_TO_EMAIL)
- Double-check secret values for typos

### "AccessDenied" error
- Verify AWS_ROLE_ARN is correct: `arn:aws:iam::640721114561:role/tradingops-github-actions-role`
- Check IAM role trust policy: `aws iam get-role --role-name tradingops-github-actions-role`

### Workflow doesn't trigger
- Verify you pushed to `main` branch (not feature branch)
- Check the files changed match the trigger paths
- Wait a few seconds and refresh the Actions tab

### Lambda test invocation fails
- Check CloudFormation stack creation succeeded: `aws cloudformation describe-stacks --stack-name tradingops --region ap-southeast-2`
- Verify Lambda function exists: `aws lambda list-functions --region ap-southeast-2 | grep tradingops`

## Security Notes

✅ **Benefits of this setup:**
- No long-lived AWS credentials stored in GitHub
- Credentials issued on-demand via OIDC
- Trust policy restricted to your repository and main branch
- Automatically revoked if repository is compromised

✅ **Best practices:**
- Secrets are encrypted by GitHub
- Rotate API keys periodically
- Review IAM permissions monthly
- Audit GitHub Actions logs for failed deployments

## Next Steps

1. Add all required GitHub Secrets
2. Make a small test change to `indicators/` or `algo/`
3. Push to main and watch the workflow run
4. Verify Lambda was invoked successfully

For detailed deployment information, see [DEPLOYMENT.md](DEPLOYMENT.md)
