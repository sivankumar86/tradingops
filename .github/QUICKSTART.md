# GitHub Actions CI/CD - Quick Start

## 🚀 Setup (5 minutes)

### Step 1: Verify IAM Role ✅ (Already Done)
```bash
# The role has been created:
# Role: tradingops-github-actions-role
# ARN: arn:aws:iam::640721114561:role/tradingops-github-actions-role
```

### Step 2: Add GitHub Secrets ⚠️ (TODO - You Do This)

Go to: https://github.com/sivankumar86/tradingops/settings/secrets/actions

Add these 5 secrets:

```
1. AWS_ROLE_ARN
   Value: arn:aws:iam::640721114561:role/tradingops-github-actions-role

2. SAMCO_API_KEY
   Value: 6def95b95d8975e2d66bfc75db667d7d50af668158338ae34a84b60105079e08

3. SAMCO_API_SECRET
   Value: 547dd3201d9f1b4e3894ce0d84fbd1c8395099bb7741349bb9fcf58fada1b997375269a6aa63e42d6ed6927d49624c86181ccccd602287846236cfc9753a22a24af2455e7f500c2b61ba7fa6d2f0b4eb

4. ALPHAVANTAGE_API_KEY
   Value: (your key)

5. SES_TO_EMAIL
   Value: (your email)
```

## ✨ How It Works

**Push code** → **Workflow detects changes** → **Auto-deploys** → **Tests Lambda** → **Done!**

### Change Detection
- 📊 Change `indicators/` → Deploys indicators Lambda
- 📈 Change `algo/` → Deploys algo Lambda
- 🔧 Change both → Deploys both (in parallel)
- 📝 Change `requirements.txt` → Deploys both

### View Results
- Go to: https://github.com/sivankumar86/tradingops/actions
- Click the workflow run
- View detailed logs and status

## 🧪 Test It

### Test 1: Indicators Deployment
```bash
# Make a small change to indicators
echo "# Test" >> indicators/main.py

# Commit and push
git add indicators/main.py
git commit -m "Test indicators deployment"
git push

# Watch at: https://github.com/sivankumar86/tradingops/actions
# ✓ deploy-indicators job should run and succeed
# ✓ Lambda should be tested
```

### Test 2: Algo Deployment
```bash
# Make a small change to algo
echo "# Test" >> algo/strategy.py

# Commit and push
git add algo/strategy.py
git commit -m "Test algo deployment"
git push

# Watch at: https://github.com/sivankumar86/tradingops/actions
# ✓ deploy-algo job should run and succeed
# ✓ Lambda should be tested
```

## 📚 Documentation Files

| File | Purpose |
|------|---------|
| [CI-CD-SUMMARY.md](CI-CD-SUMMARY.md) | Overview and architecture |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Detailed deployment guide |
| [SETUP-SECRETS.md](SETUP-SECRETS.md) | Secrets configuration |
| [QUICKSTART.md](QUICKSTART.md) | This file |

## 🔍 Monitoring

### View workflow status
```bash
# See all workflow runs
# https://github.com/sivankumar86/tradingops/actions

# Check Lambda logs
aws logs tail /aws/lambda/tradingops-tradingops --follow
aws logs tail /aws/lambda/tradingops-paper-tradingops-paper --follow
```

### Verify deployment
```bash
# Check if stack was updated
aws cloudformation describe-stacks \
  --stack-name tradingops \
  --region ap-southeast-2

# Check if Lambda has new code
aws lambda get-function \
  --function-name tradingops-tradingops \
  --region ap-southeast-2 \
  --query 'Configuration.LastModified'
```

## ✅ Checklist

- [ ] GitHub Actions workflow created (`.github/workflows/deploy.yml`)
- [ ] IAM role created (`tradingops-github-actions-role`)
- [ ] GitHub Secrets added (5 secrets)
- [ ] Test indicators deployment
- [ ] Test algo deployment
- [ ] Monitor workflow logs
- [ ] Verify Lambda invocations

## 🎯 That's It!

Your CI/CD pipeline is ready. Every time you push to `main`:

1. ✅ Changes are detected
2. ✅ Appropriate stacks are deployed
3. ✅ Lambda functions are tested
4. ✅ Deployment status is visible in GitHub Actions

No manual deployment needed anymore!

---

**Questions?** See [DEPLOYMENT.md](DEPLOYMENT.md) for detailed troubleshooting.
