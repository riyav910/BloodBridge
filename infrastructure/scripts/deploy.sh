#!/usr/bin/env bash
set -euo pipefail

ENVIRONMENT="${1:-staging}"
REGION="${2:-ap-south-1}"
CORS_ORIGINS="${3:-http://localhost:5173,http://127.0.0.1:5173}"
STACK_NAME="bloodbridge-${ENVIRONMENT}"

echo "Building BloodBridge backend SAM package (${ENVIRONMENT})..."
sam build --template-file infrastructure/template.yaml

echo "Deploying stack ${STACK_NAME} to ${REGION}..."
sam deploy \
  --stack-name "${STACK_NAME}" \
  --region "${REGION}" \
  --capabilities CAPABILITY_IAM \
  --resolve-s3 \
  --no-confirm-changeset \
  --no-fail-on-empty-changeset \
  --parameter-overrides "Environment=${ENVIRONMENT}" "CorsOrigins=${CORS_ORIGINS}"

read_output() {
  aws cloudformation describe-stacks --stack-name "${STACK_NAME}" --region "${REGION}" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}

API_URL="$(read_output ApiUrl)"
FRONTEND_URL="$(read_output FrontendUrl)"
BUCKET="$(read_output FrontendBucketName)"
DIST_ID="$(read_output CloudFrontDistributionId)"
POOL_ID="$(read_output UserPoolId)"
CLIENT_ID="$(read_output UserPoolClientId)"

echo "Building frontend (Cognito mode) pointing at ${API_URL}..."
cd frontend
VITE_API_BASE_URL="${API_URL}" \
VITE_AUTH_MODE="cognito" \
VITE_COGNITO_REGION="${REGION}" \
VITE_COGNITO_USER_POOL_ID="${POOL_ID}" \
VITE_COGNITO_CLIENT_ID="${CLIENT_ID}" \
  npm ci
VITE_API_BASE_URL="${API_URL}" \
VITE_AUTH_MODE="cognito" \
VITE_COGNITO_REGION="${REGION}" \
VITE_COGNITO_USER_POOL_ID="${POOL_ID}" \
VITE_COGNITO_CLIENT_ID="${CLIENT_ID}" \
  npm run build

aws s3 sync dist/ "s3://${BUCKET}/" --delete --region "${REGION}"
aws cloudfront create-invalidation --distribution-id "${DIST_ID}" --paths "/*" >/dev/null
echo "BloodBridge (${ENVIRONMENT}) deployed successfully! URL: ${FRONTEND_URL}"
echo "Reminder: re-run with CORS_ORIGINS=\"${FRONTEND_URL},http://localhost:5173\" if this was the first deploy."
