# 03: Private RDS PostgreSQL with pgvector (#107)

**Time:** about 20 minutes of clicking, then 10 to 20 minutes waiting. **Region:**
`us-east-1`. **Bills while idle:** yes. ≈ $0.016/h while running, plus storage
(≈ $0.08/day) even when stopped. **Stop it at the end of every session.**

## Why
The course requires a managed relational database. RDS runs PostgreSQL for us (patching,
backups, encryption), and PostgreSQL 16 on RDS ships the **pgvector** extension, which we
keep ready for semantic retrieval. The migration runs `CREATE EXTENSION vector`, so no
parameter group change is needed.

The security goals:
- **Public access: No** and private subnets. The instance gets only a private IP, so it
  can't be reached from the internet, even with the password.
- **`sg-rds`** accepts 5432 only from `sg-lambda`.
- **Storage encryption** with the AWS-managed KMS key (data at rest).
- **Master password managed in Secrets Manager.** RDS generates the password and stores it
  in a secret. Nobody types, sees or commits it, and the `api` Lambda reads it at runtime
  through the VPC endpoint from guide 02.

## Before you start
- Guide 02 is done: `ai-closet-vpc`, two private subnets, `sg-rds`.
- Spike check 3 passed (the lab allows PostgreSQL 16 on a micro class).

## Steps

### A. DB subnet group
1. Console → **RDS** → **Subnet groups** → **Create DB subnet group**.
2. **Name:** `ai-closet-db-subnets`. **Description:** "Private subnets for ai-closet".
   **VPC:** `ai-closet-vpc`.
3. **Availability Zones:** the two AZs from guide 02. **Subnets:** the two private subnets.
4. **Create**.

*Why:* the subnet group tells RDS which subnets it may place the instance in. Using only
private subnets is what keeps it off the internet.

### B. Create the database
RDS → **Databases** → **Create database**. Settings not listed: leave the default.

| Section | Setting | Value | Why |
|---|---|---|---|
| Creation method | | **Standard create** | Shows every option, so nothing public sneaks in |
| Engine | Engine type | **PostgreSQL** | |
| | Engine version | latest **PostgreSQL 16.x** | pgvector supported; matches local Docker (16) |
| Templates | | **Free tier** if offered, else **Dev/Test** | Free tier preselects a micro class and single-AZ |
| Availability | Deployment | **Single-AZ DB instance** | Multi-AZ doubles the cost; fine for a class project |
| Settings | DB instance identifier | `ai-closet-db` | |
| | Master username | `closet_admin` | Not secret, but avoid the default `postgres` |
| | Credentials management | **Managed in AWS Secrets Manager** | No password in anyone's hands; see Why |
| | Encryption key for the secret | default `aws/secretsmanager` | Lets LabRole decrypt without a custom key policy |
| Instance configuration | Class | **db.t4g.micro** (or **db.t3.micro**) | Cheapest burstable class |
| Storage | Type / size | **gp3**, **20 GiB** | Minimum; plenty for the demo |
| | Storage autoscaling | **off** | Avoids surprise growth |
| Connectivity | Compute resource | **Don't connect to an EC2 compute resource** | We have no EC2 |
| | VPC | `ai-closet-vpc` | |
| | DB subnet group | `ai-closet-db-subnets` | |
| | **Public access** | **No** | The key setting for #107 |
| | VPC security group | **Choose existing** → `sg-rds` only (remove `default`) | |
| | Availability Zone | No preference | |
| | RDS Proxy | off | Extra cost; Lambda volume is tiny |
| | Database port | `5432` | |
| Database authentication | | **Password authentication** | |
| Monitoring | Performance Insights / Database Insights | Standard / free retention if shown, else off | |
| | **Enhanced Monitoring** | **off** | It needs a new IAM role, which the Learner Lab blocks |
| Additional configuration | **Initial database name** | `closet` | Without it, no `closet` DB is created and `DB_NAME` fails |
| | Backup retention | `1` day | Enough for the project; free up to the DB size |
| | **Encryption** | **Enable encryption**, key `aws/rds` | Data at rest |
| | Auto minor version upgrade | on | |
| | **Deletion protection** | **off** for the lab | So teardown works. Production: on |
| Tags | | `project` = `ai-closet` | |

Check the **Estimated monthly costs** box at the bottom shows a micro class, then
**Create database**. Close the "view credential details" pop-up; there's nothing to copy,
since the password lives in Secrets Manager.

### C. Wait, then record
Creation takes 10 to 20 minutes. Do guide 04 or 05 meanwhile.

When the status is **Available**, open `ai-closet-db`:
1. **Connectivity & security** tab: copy the **Endpoint** (like
   `ai-closet-db.<random>.us-east-1.rds.amazonaws.com`). Confirm **Publicly accessible: No**.
2. **Configuration** tab → **Master credentials ARN**: click it. It opens the secret in
   Secrets Manager. Record the **Secret name** (like `rds!db-<uuid>`), not the ARN.
   - Don't click **Retrieve secret value** unless you must, and never paste it anywhere.
   - The secret holds only `username` and `password`. Host and DB name come from Lambda env
     vars (guide 09).
   - **Rotation:** RDS rotates this password automatically (every 7 days by default). The
     `api` Lambda reads the secret on cold start, so a rotation mid-demo could break warm
     instances' new connections. Either leave it (the window is small) or set rotation to a
     longer schedule for the lab (Secrets Manager → the secret → **Rotation** → Edit; the
     label may differ).

### D. Stop/start routine
- **End of session:** RDS → Databases → select `ai-closet-db` → **Actions → Stop
  temporarily** → acknowledge. Storage still bills; compute stops.
- **Start of session:** **Actions → Start**. About 5 minutes to *Available*.
- AWS restarts a stopped instance by itself after **7 days**.
- Check the lab Readme for whether the lab itself stops RDS at session end; don't rely on it.

## Record (non-secret)
- Instance: `ai-closet-db`, PostgreSQL version `16.__`, class `db.t__.micro`
- Endpoint hostname (goes into `DB_HOST`)
- Secret **name** `rds!db-…` (goes into `DB_SECRET_NAME`)
- DB name `closet`, master username `closet_admin`
- Publicly accessible: No; encrypted: Yes

## Verify
```sh
# 1. Not public, encrypted, in the right subnet group (read-only)
aws rds describe-db-instances --region us-east-1 --db-instance-identifier ai-closet-db \
  --query 'DBInstances[0].{status:DBInstanceStatus,engine:EngineVersion,class:DBInstanceClass,public:PubliclyAccessible,encrypted:StorageEncrypted,subnetGroup:DBSubnetGroup.DBSubnetGroupName,dbName:DBName}'
# expect public: false, encrypted: true, dbName: closet

# 2. The endpoint resolves to a private 10.0.x.x address
dig +short <rds-endpoint>

# 3. Connecting from the internet times out (macOS nc; on Linux use -w 5)
nc -vz -G 5 <rds-endpoint> 5432
# expect a timeout, never "succeeded"
```

The pgvector check (`vector` extension present) happens in guide 09, when the `migrate`
action runs inside the VPC.

## Screenshot
The **Connectivity & security** tab showing *Publicly accessible: No*, the VPC, subnet group
and `sg-rds`. Crop out the account ID and the **Master credentials ARN** (it contains the
account ID). The endpoint hostname is fine to show.

## Secrets check
- Never retrieve, paste, screenshot or commit the master password.
- Record the secret **name**, not its ARN.
