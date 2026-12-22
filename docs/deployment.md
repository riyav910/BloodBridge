# BloodBridge – Local Development & AWS Deployment Guide

## 1. Local Development (Zero AWS Credentials Needed)

The backend runs with an in-memory DynamoDB-compatible single-table store seeded with illustrative synthetic Gorakhpur regional data across all 5 user roles, and the frontend defaults to `VITE_AUTH_MODE=local`.

### Start Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
API docs: `http://127.0.0.1:8000/docs`

### Start Frontend
```powershell
cd frontend
npm install
npm run dev
```
App URL: `http://localhost:5173` (Demo password: `Password@123`).

### Run Automated Tests & Linting
```powershell
cd backend
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 2. Manual AWS Deployment via **AWS CloudShell** (No IAM User Needed)

Ideal for the AWS Free Tier / Projects experience: CloudShell runs Amazon Linux in your browser already authenticated to your project account (no static access keys or Docker Desktop required).

### Step A: Verify SES Sender Email (`ap-south-1`)
1. Open **AWS Console → Amazon SES → Verified identities** (region: **Mumbai `ap-south-1`**).
2. Verify your sender email address (and any test recipient emails while SES is in sandbox mode).

### Step B: Deploy Backend Stack from CloudShell
1. Click the **CloudShell** (`>_`) icon in the top AWS Console bar.
2. Push your repo to GitHub and clone it (or upload a zip excluding `node_modules/` and `backend/.venv/`).
3. Run:
   ```bash
   pip install --user aws-sam-cli
   sam validate --template-file infrastructure/template.yaml --region ap-south-1
   sam build --template-file infrastructure/template.yaml
   sam deploy --guided --region ap-south-1
   ```
   Suggested answers:
   - Stack name: `bloodbridge-staging`
   - Region: `ap-south-1`
   - Environment: `staging`
   - `SesSenderEmail`: your verified SES email
   - `BudgetAlertEmail`: your billing alert email
   - `MonthlyBudgetLimitUsd`: `15`
   - `CorsOrigins`: `http://localhost:5173,http://127.0.0.1:5173` (update after you get `FrontendUrl`)
   - Allow IAM role creation: `Y`

4. Note the CloudFormation Outputs:
   - `ApiUrl`
   - `FrontendUrl`
   - `FrontendBucketName`
   - `CloudFrontDistributionId`
   - `UserPoolId`
   - `UserPoolClientId`

### Step C: Update CORS with Your Live CloudFront URL
In CloudShell (reuses saved `samconfig.toml`):
```bash
sam deploy --no-confirm-changeset \
  --parameter-overrides Environment=staging CorsOrigins="https://YOUR-CLOUDFRONT-DOMAIN.cloudfront.net,http://localhost:5173"
```

### Step D: Build & Publish Frontend (Cognito Auth Enabled)
Build locally on Windows (keeps CloudShell disk usage tiny), upload `dist/` to S3, and invalidate CloudFront:
```powershell
cd frontend
$env:VITE_API_BASE_URL = "https://YOUR-API-ID.execute-api.ap-south-1.amazonaws.com/staging"
$env:VITE_AUTH_MODE = "cognito"
$env:VITE_COGNITO_REGION = "ap-south-1"
$env:VITE_COGNITO_USER_POOL_ID = "ap-south-1_XXXXXXXXX"
$env:VITE_COGNITO_CLIENT_ID = "YOUR_APP_CLIENT_ID"
npm ci
npm run build
```
Upload the contents of `frontend/dist/` to your `bloodbridge-staging-web-...` S3 bucket (via Console or CLI) and invalidate `/*` on your CloudFront distribution.

### Step E: Promote Your First Admin / Medical Verifier User
For security, self-registration (`custom:role`) only allows `requester`, `donor`, and `institution`. Privileged roles (`admin`, `verifier`) **must** be assigned via Cognito User Pool Groups:
1. Register your account normally on the live site and verify your email code.
2. In **AWS Console → Cognito → User Pools → `bloodbridge-staging-users` → Groups → `admin` (or `verifier`)**, click **Add user to group** and add your account.
   *(Or via CloudShell: `aws cognito-idp admin-add-user-to-group --user-pool-id POOL_ID --username your@email.com --group-name admin`)*
3. Sign out and sign back in to receive the updated group claim in your ID token.

### Clean Teardown
Empty both S3 buckets, then delete the stack:
```bash
aws s3 rm s3://YOUR-FRONTEND-BUCKET --recursive
aws s3 rm s3://YOUR-DOCS-BUCKET --recursive
sam delete --stack-name bloodbridge-staging --region ap-south-1
```

### Cost Guardrails Configured in `infrastructure/template.yaml`
- **DynamoDB On-Demand (`PAY_PER_REQUEST`)**: Zero idle cost.
- **No EC2 / RDS / NAT Gateway**: Pure serverless Lambda + API Gateway + S3 + CloudFront.
- **CloudWatch Log Retention**: 14 days.
- **AWS Budgets**: Alerts at 25%, 50%, and 100% of your monthly limit.
- **CloudFront `PriceClass_200`**: India edge coverage at lower bandwidth cost.
