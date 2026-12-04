# 00: Conventions, cost guardrails and the stop/start plan (#105)

**Time:** about 20 minutes. **Region:** `us-east-1`. Read this before creating anything
in guides 02 to 12; every guide follows these rules.

## Why
The Learner Lab gives a **fixed credit**. If it runs out, the account is disabled and the
project goes with it. Most of our stack is serverless and costs nothing while idle, but two
pieces bill **every hour they exist**, used or not: the RDS instance and the Secrets Manager
VPC interface endpoint. A tag on every resource lets you find all of it in one search, at
teardown or when the bill looks wrong.

## Before you start
- Guide 00 (Learner Lab spike) is done, and `docs/learner-lab-findings.md` says whether
  **Budgets** work (check 11).
- You know the lab's credit, session length and end date (from the lab Readme).

## Naming
| Thing | Name |
|---|---|
| Prefix for every AWS resource | `ai-closet-` (security groups: `sg-lambda`, `sg-rds`, `sg-endpoint`) |
| Region | `us-east-1` only |
| Tag on everything taggable | `project` = `ai-closet` |
| Optional second tag | `Name` = the resource name (the VPC wizard adds it for you) |

Record **names**, never IDs or ARNs, in the repo. ARNs contain the 12-digit account ID.

## Steps

### A. Apply the tag
1. On every create form in guides 02 to 12, find **Tags** (often under *Additional
   configuration* or a collapsed *Tags - optional* section; the label may differ slightly)
   → **Add new tag** → Key `project`, Value `ai-closet`.
2. If you forget, add it later: open the resource → **Tags** tab → **Manage tags**.
3. Things that cannot be tagged or don't need it: Cloudflare settings, Google Cloud,
   Turnstile, API routes. They aren't billed by AWS.

### B. Try a budget alarm
1. Console search → **Billing and Cost Management** → **Budgets** → **Create budget**.
2. **Use a template (simplified)** → **Monthly cost budget**.
3. Name `ai-closet-budget`, amount: about **half** your remaining credit (for example
   `25` for a $50 lab), email: your own address.
4. **Create budget**.
5. Record the result in `docs/learner-lab-findings.md`:
   - **Worked:** you get emails at 85% and 100% of the amount. Note the amount.
   - **Access denied** (common in Learner Lab): use the manual routine in section C.

**Why half:** the alarm fires on *actual* spend, which lags by hours. Half leaves room to
react before the account is cut off.

### C. Manual cost check (replaces the budget if denied)
At the **start and end of every lab session**:
1. Look at the lab panel's credit line ("Used $X of $Y"; the label may differ). It updates
   with a delay of several hours, so compare against the estimate below, not the minute.
2. RDS → **Databases**: status should be **Stopped** unless you're working.
3. VPC → **Endpoints**: note whether the Secrets Manager endpoint exists (it bills hourly).
4. Write one line in `docs/learner-lab-findings.md` under a *Cost log* heading:
   `2026-12-05 09:10 used $3.20, RDS stopped, endpoint present`.

### D. Daily cost estimate (us-east-1, on-demand, approximate)
| Resource | Rate | Per day if left on |
|---|---|---|
| RDS `db.t4g.micro` instance (running) | ≈ $0.016/h | ≈ $0.38 |
| RDS 20 GB gp3 storage (bills even when stopped) | ≈ $0.115/GB-month | ≈ $0.08 |
| Secrets Manager interface endpoint, 2 AZs | ≈ $0.01/h per AZ | ≈ $0.48 |
| RDS-managed secret | $0.40/month | ≈ $0.01 |
| Lambda, API Gateway, S3, Cognito, CloudWatch | free tier or pennies at demo volume | ≈ $0.00 to $0.05 |
| S3 gateway endpoint, VPC, subnets, SGs | free | $0 |
| Cloudflare, Turnstile, Google OAuth | free | $0 |
| **Total, everything left on** | | **≈ $1.00/day** |
| **Total, RDS stopped, endpoint kept** | | **≈ $0.57/day** |
| **Total, RDS stopped, endpoint deleted** | | **≈ $0.09/day** |

Prices change; check the AWS pricing pages if the credit line drifts from this. OpenAI
usage bills your OpenAI account, not the lab.

### E. Stop/start plan
| When | Do |
|---|---|
| Starting a work session | Start the lab → RDS → select `ai-closet-db` → **Actions → Start** (takes about 5 minutes). Recreate the endpoint if you deleted it (guide 02, step 8). |
| Ending a work session | RDS → **Actions → Stop temporarily** → acknowledge. |
| Away more than a day | Also delete the Secrets Manager endpoint (guide 13 shows how); recreate it next time. |
| After the final demo | Follow guide 13 (teardown). |

**Note:** AWS **automatically restarts** a stopped RDS instance after **7 days**. If the lab
lasts longer than that, stop it again, or delete it after grading.

## Record (non-secret)
- Budget result: created (amount $__) or denied
- Tag convention applied: `project=ai-closet`
- Credit at start of the project: $__ used of $__

## Verify
List everything with the tag (read-only). The `sed` hides the account ID before you look at
or paste the output:

```sh
aws resourcegroupstaggingapi get-resources --region us-east-1 \
  --tag-filters Key=project,Values=ai-closet \
  --query 'ResourceTagMappingList[].ResourceARN' --output text \
  | tr '\t' '\n' | sed -E 's/:[0-9]{12}:/:<account-id>:/'
```

Or in the Console: **Resource Groups & Tag Editor → Tag Editor** → Region `us-east-1`,
Resource types *All supported*, Tag key `project`, value `ai-closet` → **Search resources**.

## Screenshot
The Budgets page showing `ai-closet-budget` (or the access-denied message). Crop out the
account ID and email in the top-right menu.

## Secrets check
Nothing here is secret, but the `aws` output contains ARNs: always keep the `sed`, and
never paste raw ARNs into the repo or chat.
