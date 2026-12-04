# 00: Learner Lab spike: does the lab allow everything we need? (#99)

**Time:** about 45 minutes. **Region:** `us-east-1` for everything (Cognito, Lambda,
RDS, API Gateway). ACM certificates for a *regional* API custom domain must be in the
**same region as the API**, so also `us-east-1`.

## Why
AWS Academy Learner Lab accounts block IAM role creation and limit some services.
Our design relies on a few things that could be blocked. Finding that out now costs
45 minutes; finding out on Saturday costs the project. Create each test resource,
see whether it works, then **delete it**.

Record each result in `docs/learner-lab-findings.md` (template at the end of this guide).

## Before you start
1. Start the lab → open the **Readme** in the lab panel. Note:
   - **Credit** (e.g. $50 or $100) and how much is used
   - **Session length** (usually 4 hours), and what happens at session end. EC2 is
     stopped; check whether the Readme says anything about RDS.
   - **Allowed regions**
   - **Lab end date**
   - Any listed restrictions for Cognito, RDS, ACM and Lambda
2. Open **IAM → Roles → LabRole**:
   - **Trust relationships** tab: confirm `lambda.amazonaws.com` is a trusted service.
     That is what lets our Lambdas use LabRole.
   - **Permissions** tab: skim the policies. Note whether `lambda:InvokeFunction`,
     `s3:*`, `secretsmanager:GetSecretValue`, `ec2:CreateNetworkInterface` (needed
     for a Lambda in a VPC) and `logs:*` are allowed.

## Checks

| # | Check | How | Pass looks like |
|---|---|---|---|
| 1 | **Cognito user pool with managed login domain** | Cognito → Create user pool → "Single-page application" → email sign-in → name `spike-pool`. Then **Branding → Domain** → create a Cognito prefix domain like `spike-<random>`. | Pool is created and the domain shows *Active*. Open **View login page**: the managed login page loads. |
| 2 | **ACM certificate request** | Certificate Manager (`us-east-1`) → Request → public → `spike.DOMAIN` → DNS validation. | Request accepted, status *Pending validation*. You don't need to validate it, just delete it. If the zone is already Active, you can add the CNAME in Cloudflare (**DNS only**, grey cloud) and watch it issue. |
| 3 | **RDS PostgreSQL with pgvector** | RDS → Create database → Standard → PostgreSQL → engine **16.x** (pgvector is supported on 16.x) → Free tier / `db.t4g.micro` (or `db.t3.micro`) → Public access **No** → **don't wait for it**. Just check the form lets you get to *Create*, then cancel. Or create it and delete it right away, without a final snapshot. | The instance class and engine version can be chosen without a permissions error. |
| 4 | **VPC interface endpoint for Secrets Manager** | VPC → Endpoints → Create → AWS services → `com.amazonaws.us-east-1.secretsmanager` → default VPC, one subnet, default security group → Create. Then **delete** it (endpoints bill per hour). | Creates without an *UnauthorizedOperation* error. |
| 5 | **Lambda with LabRole** | Lambda → Create function → `spike-fn`, Python 3.13 → **Use an existing role → LabRole** → Create. | Created. *Test* with the default event returns 200. |
| 6 | **Lambda → Lambda invoke** | Create a second function `spike-caller` (LabRole) with the code below, then *Test*. | Returns `200` and `spike-fn`'s output. This proves `ai` can call `api`. |
| 7 | **Lambda in a VPC** | `spike-fn` → Configuration → VPC → Edit → default VPC, 2 subnets, default SG → Save. | Saves (LabRole may lack ENI permissions; that would be a blocker). Then remove the VPC config. |
| 8 | **S3 from Lambda** | Create bucket `spike-<random>`. In `spike-caller`, add `boto3.client("s3").list_objects_v2(Bucket="spike-<random>")` and test it. | No AccessDenied. |
| 9 | **Secrets Manager** | Secrets Manager → Store a new secret → Other → key `x` value `y` → name `spike/secret`. Read it from `spike-caller` with `get_secret_value`. | Value returned. Delete with "schedule deletion, 7 days" (the minimum). |
| 10 | **HTTP API Gateway** | API Gateway → Create → HTTP API → integration `spike-fn` → Create → open the invoke URL. | Response from the Lambda. |
| 11 | **Budgets** (for #105) | Billing → Budgets → Create. | Either it works (record that) or it's denied (record that, plus our manual check routine). |

Code for `spike-caller` (check 6):

```python
import json, boto3

def lambda_handler(event, context):
    r = boto3.client("lambda").invoke(FunctionName="spike-fn", Payload=b"{}")
    return {"status": r["StatusCode"], "body": json.loads(r["Payload"].read())}
```

## Clean up (important: these bill or clutter)
Delete: both Lambdas, the HTTP API, the VPC endpoint, the S3 bucket, the RDS instance (if
you created one), the ACM request, the Cognito pool (delete its domain first), and the
secret (scheduled). Also delete the CloudWatch log groups `/aws/lambda/spike-*` if you like.

## Findings template: `docs/learner-lab-findings.md`

```markdown
# Learner Lab findings (YYYY-MM-DD)

- Credit: $__ total, $__ used. Session length: __ h. Lab ends: ____.
- Region(s) allowed: ____
- LabRole trusted by Lambda: yes/no

| # | Check | Result | Notes / workaround |
|---|---|---|---|
| 1 | Cognito managed login domain | pass/fail | |
| 2 | ACM request | | |
| 3 | RDS PostgreSQL 16 micro | | |
| 4 | Secrets Manager VPC endpoint | | |
| 5 | Lambda with LabRole | | |
| 6 | Lambda → Lambda invoke | | |
| 7 | Lambda in VPC | | |
| 8 | S3 from Lambda | | |
| 9 | Secrets Manager read | | |
| 10 | HTTP API | | |
| 11 | Budgets | | |

Test resources deleted: yes
```

Paste the filled table back to Claude (no account IDs). Any **fail** changes the design,
and we'll decide the workaround together.
