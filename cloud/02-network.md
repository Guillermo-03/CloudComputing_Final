# 02: VPC, private subnets, security groups and endpoints (#106)

**Time:** about 30 minutes. **Region:** `us-east-1`. **Bills while idle:** the Secrets
Manager interface endpoint (≈ $0.01/h per AZ). Everything else here is free.

## Why
The database must not be reachable from the internet (course requirement: private data
tier). So RDS and the `api` Lambda live in **private subnets**: subnets whose route table has
no route to an internet gateway. Nothing inside can reach the internet, and nothing outside
can reach in.

That raises one problem: `api` must read the database password from **Secrets Manager**,
which is a public AWS API. The usual answer is a NAT Gateway (≈ $0.045/h plus data), but we
don't need general internet access, only two AWS services. So:

- an **interface endpoint** for Secrets Manager puts a private IP for the service inside our
  subnets, and
- a **gateway endpoint** for S3 (free) adds an S3 route to the private route tables, because
  `api` deletes photos from the bucket. (Presigned upload and download URLs are signed
  locally and need no network call.)

The `ai` Lambda, which calls OpenAI, stays **outside** the VPC and reaches the database
only by invoking `api`. That's why no NAT is needed at all.

**Security groups** are stateful firewalls attached to network interfaces. We chain them by
reference, not by IP: "allow 5432 from anything wearing `sg-lambda`". That's least
privilege at the network layer.

## Before you start
- Guide 00 spike passed checks 4 (interface endpoint) and 7 (Lambda in a VPC).
- Read `00-conventions.md` (tag `project=ai-closet` on everything).

## Steps

### A. VPC and subnets (one wizard)
1. Console → **VPC** → **Your VPCs** → **Create VPC**.
2. **Resources to create:** **VPC and more**.
3. **Name tag auto-generation:** on, value `ai-closet`. The wizard names things
   `ai-closet-vpc`, `ai-closet-subnet-private1-us-east-1a` and so on.
4. **IPv4 CIDR block:** `10.0.0.0/16`. **IPv6:** none. **Tenancy:** Default.
5. **Number of Availability Zones:** `2`.
   *Why:* an RDS DB subnet group requires subnets in at least two AZs, even for a
   single-AZ instance.
6. **Number of public subnets:** `0`. **Number of private subnets:** `2`.
   Leave the suggested CIDRs (or use `10.0.1.0/24` and `10.0.2.0/24`; either works).
7. **NAT gateways:** **None**. *Why:* billed hourly and not needed (see Why).
8. **VPC endpoints:** **S3 Gateway**. The wizard creates it and attaches it to both
   private route tables.
9. **DNS options:** both **Enable DNS hostnames** and **Enable DNS resolution** checked.
   *Why:* the Secrets Manager endpoint's *private DNS* only works with both on.
10. **Additional tags:** add `project` = `ai-closet`.
11. **Create VPC**. The preview should show 1 VPC, 2 private subnets, 2 route tables,
    1 S3 endpoint and **no** internet gateway. (If an internet gateway appears, you left a
    public subnet in; go back.)

### B. Security groups
VPC → **Security groups** → **Create security group**, three times. For each: VPC =
`ai-closet-vpc`, tag `project=ai-closet`, leave **outbound** at the default (all traffic).

| Name (and description) | Inbound rules |
|---|---|
| `sg-lambda`: "api Lambda ENIs" | **none** (delete any default row) |
| `sg-rds`: "Postgres from api Lambda only" | Type **PostgreSQL** (TCP 5432), Source **Custom** → pick `sg-lambda` |
| `sg-endpoint`: "Secrets Manager endpoint from api Lambda" | Type **HTTPS** (TCP 443), Source **Custom** → pick `sg-lambda` |

Create `sg-lambda` **first**, so the other two can reference it.

*Why no inbound on `sg-lambda`:* Lambda is invoked through the Lambda service, never by
inbound network connections. Its ENIs only make outbound calls.
*Why outbound left open:* there is no route out of the VPC anyway. Production could narrow
it to 5432 → `sg-rds`, 443 → `sg-endpoint` and 443 → the S3 prefix list.

### C. Secrets Manager interface endpoint
1. VPC → **Endpoints** → **Create endpoint**.
2. **Name:** `ai-closet-secretsmanager`. **Type** (or *Service category*): **AWS services**.
3. **Services:** search `secretsmanager` → select `com.amazonaws.us-east-1.secretsmanager`
   (type *Interface*).
4. **VPC:** `ai-closet-vpc`. Under **Additional settings**, **Enable DNS name** checked.
   *Why:* with private DNS, the normal hostname `secretsmanager.us-east-1.amazonaws.com`
   resolves to the endpoint's private IPs inside the VPC, so boto3 needs no special config.
5. **Subnets:** tick both AZs and pick the private subnet in each.
   *Cost note:* each AZ costs ≈ $0.01/h. To save credit you may pick one AZ only; Lambdas in
   the other AZ still reach it across AZs. Two is the "proper" highly available answer.
6. **Security groups:** remove `default`, select `sg-endpoint`.
7. **Policy:** Full access. (Production: restrict to `secretsmanager:GetSecretValue` on the
   DB secret.)
8. Tag `project=ai-closet` → **Create endpoint**. Status goes *Pending* → **Available** in
   a couple of minutes.

### D. Check the route tables
VPC → **Route tables** → open each `ai-closet-rtb-private…` → **Routes** tab. You should see
exactly:
- `10.0.0.0/16` → `local`
- `pl-…` (the S3 prefix list) → `vpce-…`

and **no** `0.0.0.0/0` row.

## Record (non-secret)
- VPC: `ai-closet-vpc`, `10.0.0.0/16`
- Private subnets: names and their AZs (e.g. `us-east-1a`, `us-east-1b`)
- Security groups: `sg-lambda`, `sg-rds`, `sg-endpoint`
- Endpoints: `ai-closet-secretsmanager` (interface, private DNS on, __ AZs), S3 gateway
- Created at (date/time), for the cost log

## Verify
Read-only commands (AWS CLI with the lab's credentials from **AWS Details**):

```sh
VPC_ID=$(aws ec2 describe-vpcs --region us-east-1 \
  --filters Name=tag:Name,Values=ai-closet-vpc --query 'Vpcs[0].VpcId' --output text)

# 1. No internet route: expect only 10.0.0.0/16 local and the S3 prefix list
aws ec2 describe-route-tables --region us-east-1 --filters Name=vpc-id,Values=$VPC_ID \
  --query 'RouteTables[].Routes[].[DestinationCidrBlock,DestinationPrefixListId,GatewayId]' \
  --output table

# 2. No internet gateway attached: expect an empty list
aws ec2 describe-internet-gateways --region us-east-1 \
  --filters Name=attachment.vpc-id,Values=$VPC_ID --query 'InternetGateways[].InternetGatewayId'

# 3. sg-rds allows only 5432 from sg-lambda (no IP ranges)
aws ec2 describe-security-groups --region us-east-1 \
  --filters Name=vpc-id,Values=$VPC_ID Name=group-name,Values=sg-rds \
  --query 'SecurityGroups[0].IpPermissions[].{from:FromPort,to:ToPort,cidrs:IpRanges,fromSG:UserIdGroupPairs[].GroupId}'

# 4. Endpoints: secretsmanager Interface (privateDns true) and s3 Gateway, both available
aws ec2 describe-vpc-endpoints --region us-east-1 --filters Name=vpc-id,Values=$VPC_ID \
  --query 'VpcEndpoints[].{svc:ServiceName,type:VpcEndpointType,state:State,privateDns:PrivateDnsEnabled}' \
  --output table
```

The real proof that the endpoint works comes in guide 09: the in-VPC `api` Lambda reads the
DB secret with no internet route.

## Screenshot
1. The VPC **Resource map** tab for `ai-closet-vpc` (subnets, route tables, S3 endpoint, no
   IGW).
2. `sg-rds` inbound rules showing 5432 from `sg-lambda`.
Crop out the account ID (top-right menu). VPC, subnet and SG IDs aren't secret, but you can
crop them too.

## Secrets check
No secrets are created here. Don't paste output containing `OwnerId` or `UserId` fields
(those are the account ID); the queries above leave them out.
