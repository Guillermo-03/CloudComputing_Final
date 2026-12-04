# 13: Between sessions and teardown (draft for #144)

**Status:** draft. Finish it (credit numbers, final list) after grading, as part of #144.

**Time:** 5 minutes between sessions; about 45 minutes for full teardown (mostly waiting).

## Why
Lab credit is fixed, and two resources bill every hour they exist (RDS and the Secrets
Manager interface endpoint, see `00-conventions.md`). Between sessions we stop or delete
those. At the end we delete everything, in an order that respects dependencies: AWS
refuses to delete a security group still used by a network interface, a certificate still
used by a custom domain, or a VPC with anything left in it.

## Before you start
- For full teardown: grading is done, screenshots and evidence are saved in `docs/`, and
  you've exported anything you want to keep (for example, a final `ping` output).

## Steps

### A. End of every session (keep everything, stop the meter)
1. RDS → `ai-closet-db` → **Actions → Stop temporarily**.
2. Optional, if you won't work for more than a day: VPC → **Endpoints** → select
   `ai-closet-secretsmanager` → **Actions → Delete VPC endpoints** → type `delete`.
   Recreate it next session (guide 02, section C, about 5 minutes). Until you do, the `api`
   Lambda times out on its first DB call.
3. Write the cost-log line (guide 00, section C).

Nothing else needs stopping: Lambda, API Gateway, S3, Cognito, CloudWatch and everything in
Cloudflare cost nothing while idle.

### B. Full teardown: delete in this order
Record the credit used **before** you start (lab panel) for the #144 acceptance criteria.

| # | Resource | Where / how | Notes |
|---|---|---|---|
| 1 | Cloudflare `api` and `app` DNS records | Cloudflare → DNS → Records → Delete | Stops traffic first. Keep the zone if you use the domain |
| 2 | Cloudflare rules | Rules → Configuration, Transform, Cache rules; Security → rate limiting rule | Free, but tidy. Delete the Transform Rule so the origin secret is gone |
| 3 | Turnstile widget `ai-closet` | Cloudflare → Turnstile → widget → Delete | |
| 4 | Cloudflare purge API token | My Profile → API Tokens → Roll/Delete | |
| 5 | API mapping, then custom domain `api.DOMAIN` | API Gateway → Custom domain names → API mappings → delete; then **Delete** the domain | Must go before the certificate |
| 6 | HTTP API `ai-closet-http` | API Gateway → APIs → select → **Delete** | Also removes routes, authorizer, stage |
| 7 | ACM certificate `api.DOMAIN` | Certificate Manager → **Delete** | Fails if the custom domain still exists |
| 8 | ACM validation CNAME | Cloudflare → DNS → delete `_….api` | |
| 9 | Lambda `ai-closet-ai` and `ai-closet-api` | Lambda → Functions → **Actions → Delete** | `api`'s VPC network interfaces take **up to about 20 to 40 minutes** to be released after deletion; steps 13 to 15 wait on that |
| 10 | RDS `ai-closet-db` | RDS → **Actions → Delete** → untick *Create final snapshot* (or keep one; snapshots bill for storage) → tick *I acknowledge* → untick *Retain automated backups* → type `delete me` | Deletion protection must be off (guide 03). The RDS-managed secret is deleted with the instance. Takes 5 to 10 minutes |
| 11 | DB subnet group `ai-closet-db-subnets` | RDS → Subnet groups → Delete | After the instance is gone |
| 12 | Interface endpoint `ai-closet-secretsmanager` and S3 gateway endpoint | VPC → Endpoints → select both → **Delete** | |
| 13 | Security groups `sg-rds`, `sg-endpoint`, then `sg-lambda` | VPC → Security groups → Delete | `sg-lambda` is referenced by the other two, so delete it last. If AWS says it's in use, the Lambda ENIs aren't released yet: wait and retry |
| 14 | VPC `ai-closet-vpc` | VPC → Your VPCs → **Actions → Delete VPC** | Deletes its subnets and route tables. If it complains, check **Network interfaces** for leftovers from step 9 |
| 15 | Photo bucket `ai-closet-photos-<random>` | S3 → select → **Empty** → type `permanently delete` → then **Delete** | Photos are personal data; make sure it's empty |
| 16 | App bucket `app.DOMAIN` | S3 → **Empty** → **Delete** | |
| 17 | Cognito pool | Pool → **Settings** → turn off **Deletion protection** → **Branding → Domain → Delete** the Cognito domain → then **Delete user pool** | The domain must go first |
| 18 | Google OAuth client (or the whole Google project) | Google Cloud Console → Clients → Delete; or IAM & Admin → Settings → **Shut down** project | Revokes the client secret |
| 19 | CloudWatch log groups | CloudWatch → Log groups → `/aws/lambda/ai-closet-*`, `/aws/apigateway/ai-closet-http` → Delete | |
| 20 | Budget `ai-closet-budget` (if created) | Billing → Budgets → Delete | |
| 21 | OpenAI API key | platform.openai.com → API keys → Revoke | Not AWS, but it's a live credential |

### C. Confirm nothing is left
Run the Verify commands. Anything still listed goes back into the table above.

## Record (non-secret)
- Credit used at teardown: $__ of $__; the estimate from guide 00 was $__
- Date and time of teardown
- Any resource that refused to delete and why

## Verify
```sh
# 1. Nothing tagged project=ai-closet remains (the tag index can lag a few minutes)
aws resourcegroupstaggingapi get-resources --region us-east-1 \
  --tag-filters Key=project,Values=ai-closet \
  --query 'ResourceTagMappingList[].ResourceARN' --output text \
  | tr '\t' '\n' | sed -E 's/:[0-9]{12}:/:<account-id>:/'

# 2. Spot checks for things that bill or are easy to forget (expect empty output)
aws rds describe-db-instances --region us-east-1 --query 'DBInstances[].DBInstanceIdentifier'
aws ec2 describe-vpc-endpoints --region us-east-1 --query 'VpcEndpoints[].ServiceName'
aws ec2 describe-vpcs --region us-east-1 --filters Name=tag:Name,Values=ai-closet-vpc --query 'Vpcs[].CidrBlock'
aws lambda list-functions --region us-east-1 --query "Functions[?starts_with(FunctionName,'ai-closet')].FunctionName"
aws s3 ls | grep -E 'ai-closet|app\.' || echo "no buckets"
aws rds describe-db-snapshots --region us-east-1 --query 'DBSnapshots[].DBSnapshotIdentifier'

# 3. DNS no longer points at AWS
dig +short app.DOMAIN api.DOMAIN
```

## Screenshot
The empty Tag Editor search (`project=ai-closet`, region `us-east-1`) and the lab panel's
credit line. Crop out the account ID.

## Secrets check
Teardown removes the last copies of the origin secret, Turnstile secret, Google client
secret and OpenAI key from the cloud. Revoke the OpenAI key and Cloudflare token too; delete
them from your password manager once the project is graded.
