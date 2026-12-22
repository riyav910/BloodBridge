param(
  [ValidateSet('staging', 'production')]
  [string]$Environment = 'staging',
  [string]$Region = 'ap-south-1',
  [string]$CorsOrigins = 'http://localhost:5173,http://127.0.0.1:5173'
)

$ErrorActionPreference = 'Stop'
$StackName = "bloodbridge-$Environment"

Write-Host "Building BloodBridge backend SAM package ($Environment)..." -ForegroundColor Cyan
sam build --template-file infrastructure/template.yaml --use-container

Write-Host "Deploying stack $StackName to $Region..." -ForegroundColor Cyan
sam deploy `
  --stack-name $StackName `
  --region $Region `
  --capabilities CAPABILITY_IAM `
  --resolve-s3 `
  --no-confirm-changeset `
  --parameter-overrides "Environment=$Environment" "CorsOrigins=$CorsOrigins"

$outputs = aws cloudformation describe-stacks --stack-name $StackName --region $Region --query "Stacks[0].Outputs" | ConvertFrom-Json
$frontendBucket = ($outputs | Where-Object { $_.OutputKey -eq 'FrontendBucketName' }).OutputValue
$distId = ($outputs | Where-Object { $_.OutputKey -eq 'CloudFrontDistributionId' }).OutputValue
$apiUrl = ($outputs | Where-Object { $_.OutputKey -eq 'ApiUrl' }).OutputValue
$frontendUrl = ($outputs | Where-Object { $_.OutputKey -eq 'FrontendUrl' }).OutputValue
$poolId = ($outputs | Where-Object { $_.OutputKey -eq 'UserPoolId' }).OutputValue
$clientId = ($outputs | Where-Object { $_.OutputKey -eq 'UserPoolClientId' }).OutputValue

Write-Host "Building frontend (Cognito mode) pointing at $apiUrl ..." -ForegroundColor Cyan
Push-Location frontend
$env:VITE_API_BASE_URL = $apiUrl
$env:VITE_AUTH_MODE = 'cognito'
$env:VITE_COGNITO_REGION = $Region
$env:VITE_COGNITO_USER_POOL_ID = $poolId
$env:VITE_COGNITO_CLIENT_ID = $clientId
npm ci
npm run build
aws s3 sync dist/ "s3://$frontendBucket/" --delete --region $Region
aws cloudfront create-invalidation --distribution-id $distId --paths "/*" | Out-Null
Pop-Location

Write-Host "Deployed! Frontend URL: $frontendUrl" -ForegroundColor Green
Write-Host "Reminder: re-run with -CorsOrigins `"$frontendUrl,http://localhost:5173`" if this was the first deploy." -ForegroundColor Yellow
