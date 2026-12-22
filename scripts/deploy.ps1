<#
.SYNOPSIS
  Deploys Smart Transit to Kubernetes with a given image tag.
  Used by the Jenkins "Deploy" stage, and can be run by hand.

.EXAMPLE
  .\scripts\deploy.ps1 -DockerUser myteam -Tag a1b2c3d
#>
param(
  [Parameter(Mandatory = $true)][string]$DockerUser,
  [Parameter(Mandatory = $true)][string]$Tag,
  [string]$Namespace = "transit"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$k8s = Join-Path $root "k8s"

function Invoke-Kubectl {
  & kubectl @args
  if ($LASTEXITCODE -ne 0) { throw "kubectl $args failed (exit $LASTEXITCODE)" }
}

Write-Host "Deploying tag '$Tag' for images of '$DockerUser'"

# 1. Namespace, config, database (no image placeholders)
Invoke-Kubectl apply -f (Join-Path $k8s "00-namespace.yaml")

# The DB secret must already exist (created once by hand, never committed)
& kubectl -n $Namespace get secret db-secret *> $null
if ($LASTEXITCODE -ne 0) { throw "Secret 'db-secret' is missing in namespace '$Namespace'. Create it first (see README)." }

Invoke-Kubectl apply -f (Join-Path $k8s "01-configmap.yaml")
Invoke-Kubectl apply -f (Join-Path $k8s "02-postgres-init-configmap.yaml")
Invoke-Kubectl apply -f (Join-Path $k8s "03-postgres.yaml")

# 2. Application services, with the image placeholders replaced
$images = @{
  "04-booking.yaml"    = @("BOOKING_IMAGE_PLACEHOLDER",    "$DockerUser/transit-booking-service:$Tag")
  "05-validation.yaml" = @("VALIDATION_IMAGE_PLACEHOLDER", "$DockerUser/transit-validation-service:$Tag")
}
foreach ($file in $images.Keys) {
  $placeholder, $image = $images[$file]
  $yaml = (Get-Content (Join-Path $k8s $file) -Raw).Replace($placeholder, $image)
  $yaml | & kubectl apply -f -
  if ($LASTEXITCODE -ne 0) { throw "kubectl apply $file failed" }
}

# 3. Wait until the new version is running (fails the pipeline if it never becomes ready)
Invoke-Kubectl -n $Namespace rollout status deployment/postgres --timeout=180s
Invoke-Kubectl -n $Namespace rollout status deployment/booking-service --timeout=180s
Invoke-Kubectl -n $Namespace rollout status deployment/validation-service --timeout=180s

Invoke-Kubectl -n $Namespace get "pods,svc,pvc" -o wide
Write-Host "Deployment of $Tag finished."
