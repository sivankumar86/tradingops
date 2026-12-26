# Deploy tradingops with CloudFormation

This directory deploys the daily trading analysis as an **AWS Lambda** function triggered by **Amazon EventBridge Scheduler**.

- Schedule: `cron(0 18 * * ? *)` — every day at 18:00
- Time zone: `Australia/Sydney` (AEST/AEDT handled automatically)
- Lambda region: `ap-southeast-2` (default in the deploy script)
- SES region: `ap-southeast-2` (where `anaithum.com` is verified)
- Sender: `tradingops@anaithum.com`

The template uses the AWS Serverless Application Model (SAM) transform, but it is deployed with normal `aws cloudformation` commands. SAM CLI is not required.

## What gets created

- `AWS::Serverless::Function` — Lambda (Python 3.12, 512 MB, 300 s timeout) with the code and dependencies.
- Lambda execution role — CloudWatch Logs + `ses:SendEmail`/`ses:SendRawEmail` only.
- `AWS::Scheduler::Schedule` — invokes Lambda daily.
- Scheduler execution role — `lambda:InvokeFunction` only.
- CloudWatch log group — 14-day retention.
- Lambda environment variables — the Samco/AlphaVantage credentials and email settings below.

## Parameters

| Parameter | NoEcho | Default | Purpose |
|---|---|---|---|
| `SamcoApiKey` | Yes | required | Samco OAuth app API key. |
| `SamcoApiSecret` | Yes | required | Samco OAuth app API secret. |
| `AlphaVantageApiKey` | Yes | required | US market data key. |
| `SesRegion` | No | `ap-southeast-2` | Region containing the verified SES identity. |
| `SesFromEmail` | No | `tradingops@anaithum.com` | Sender address on the verified domain. |
| `SesToEmail` | No | required | Recipient(s), comma-separated. |
| `SesIdentityDomain` | No | `anaithum.com` | Verified SES domain used to scope IAM permissions. |
| `SesConfigurationSet` | No | `my-first-configuration-set` | SES configuration set also used by the account/identity. Set empty if none. |
| `SamcoFromDate` | No | `2024-10-11` | Start date for Samco index history. |
| `AdxChange1d` | No | `2.0` | Absolute ADX change in one daily bar that triggers an alert. |
| `AdxChange3d` | No | `5.0` | Absolute ADX change over three daily bars that triggers an alert. |
| `EventLookaheadDays` | No | `14` | Days ahead to show earnings and macro events. |
| `EarningsBlackoutDays` | No | `14` | Days before earnings to flag `NO NEW TRADE`. |
| `MacroBlackoutDays` | No | `1` | Days before FOMC decisions to flag `NO NEW TRADE`. |
| `ScheduleExpression` | No | `cron(0 18 * * ? *)` | EventBridge schedule. |
| `ScheduleTimezone` | No | `Australia/Sydney` | IANA time zone for the schedule. |

`NoEcho` hides values in CloudFormation console/API responses. It is not encryption: anyone with permission to read the Lambda function configuration can see its environment variables. Use Secrets Manager instead if that is not acceptable.

## Prerequisites

1. AWS CLI v2 configured (`aws sts get-caller-identity` works).
2. `uv` installed: https://docs.astral.sh/uv/ (`brew install uv` on macOS).
3. Permission to create an S3 bucket, CloudFormation stack, Lambda function, IAM roles, and EventBridge schedules.
4. A Samco OAuth app (API key + secret) from https://tradeapi.samco.in/app/login.
5. `anaithum.com` verified in SES in the region you pass as `SesRegion` (already done in `ap-southeast-2`).

## Deploy

From the repository root:

```bash
chmod +x cloudformation/deploy.sh
./cloudformation/deploy.sh
```

The script prompts for the Samco credentials, AlphaVantage key, and email settings (input is hidden for secrets), then:

1. Creates an artifact bucket named `tradingops-cfn-artifacts-<account-id>-<region>` if needed.
2. Installs Linux/Python 3.12 wheels into `cloudformation/.build/lambda`.
3. Copies the application code and `lambda_handler.py` into the package.
4. Runs `aws cloudformation package` to upload the Lambda artifact.
5. Runs `aws cloudformation deploy` with the credentials as `NoEcho` parameter overrides.

Useful overrides:

```bash
AWS_REGION=ap-southeast-2 STACK_NAME=tradingops ./cloudformation/deploy.sh
ARTIFACT_BUCKET=my-existing-bucket ./cloudformation/deploy.sh
```

To change the schedule or SES settings later, edit the defaults in `template.yaml` and rerun the script. The AlphaVantage key, Samco credentials, and recipient email are prompted on every run.

## Test after deployment

Get the outputs:

```bash
aws cloudformation describe-stacks \
  --stack-name tradingops \
  --region ap-southeast-2 \
  --query 'Stacks[0].Outputs' \
  --output table
```

Invoke the function manually (this sends a real email if signals are found):

```bash
aws lambda invoke \
  --function-name <FunctionName-from-outputs> \
  --region ap-southeast-2 \
  "$TMPDIR/tradingops-output.json"
cat "$TMPDIR/tradingops-output.json"
```

Tail the logs:

```bash
aws logs tail /aws/lambda/tradingops-tradingops \
  --region ap-southeast-2 \
  --since 15m
```

(The log group name is `tradingops-<stack-name>`; with the default stack name it is `tradingops-tradingops`.)

## Gmail deliverability (SPF/DKIM/DMARC)

Sending from `tradingops@anaithum.com` uses the verified `anaithum.com` domain. Current DNS state:

- **DKIM:** already enabled and verified in SES (three CNAME records exist).
- **DMARC:** `_dmarc.anaithum.com` already has `v=DMARC1; p=none;`.
- **SPF:** no SPF TXT record was found for `anaithum.com`.

Add this TXT record at your DNS provider (DNS is not in Route 53 in this account):

| Type | Host/name | Value |
|---|---|---|
| TXT | `@` (or `anaithum.com`) | `v=spf1 include:amazonses.com ~all` |

If an SPF record is added later for another mail provider, merge the `include:` mechanisms into one TXT record instead of creating two SPF records.

Optionally, for stricter SPF/DMARC alignment, configure a custom MAIL FROM domain such as `mail.anaithum.com` in the SES console, then add the MX and TXT records shown by SES.

No DNS setting can guarantee Gmail inbox placement. Mark the first message as **Not spam** and add `tradingops@anaithum.com` to contacts; reputation improves as recipients engage.

## Notes

- ADX alerts fire when ADX moves at least `ADX_CHANGE_1D` in one daily bar or `ADX_CHANGE_3D` over three bars. They include +DI/-DI to show direction; ADX itself only measures trend strength.
- Event alerts use a 14-day lookahead for earnings and FOMC decisions only. Earnings (AlphaVantage) flag `NO NEW TRADE` for 14 days; FOMC decisions flag `NO NEW TRADE` for the final day by default. Weekly/monthly macro releases (jobless claims, payrolls, CPI, GDP) are intentionally excluded. Event dates can change, so verify before acting.
- The AlphaVantage free key allows 25 requests/day. The script paces requests and stops retrying after the daily quota is exhausted; US errors are logged without failing the Samco/email portion.
- `indicators/backtest.py` is a manual research tool. It is not copied into the Lambda package and never runs on the schedule. Run it only when you want to re-evaluate the rules; `backtest_results.md` is the saved report.
- At 18:00 Sydney the Indian market is still open, so the current NIFTY daily candle may be incomplete.
- To remove the resources:

```bash
aws cloudformation delete-stack --stack-name tradingops --region ap-southeast-2
```

The S3 artifact bucket and any Lambda logs retained outside CloudFormation are not deleted by this command.