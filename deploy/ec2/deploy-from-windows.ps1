param(
    [Parameter(Mandatory = $true)]
    [string]$HostName,

    [Parameter(Mandatory = $true)]
    [string]$KeyPath,

    [string]$User = "ubuntu",
    [string]$RemoteDir = "/opt/vectorless-rag"
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$BundlePath = Join-Path $env:TEMP "vectorless-rag-deploy.zip"

Write-Host "Creating deployment bundle..."
if (Test-Path $BundlePath) {
    Remove-Item $BundlePath -Force
}

$exclude = @(
    ".git",
    ".venv",
    "__pycache__",
    "logs",
    "uploads",
    ".env",
    "*.pyc"
)

$files = Get-ChildItem -Path $ProjectRoot -Recurse -File | Where-Object {
    $relative = $_.FullName.Substring($ProjectRoot.Path.Length + 1)
    foreach ($pattern in $exclude) {
        if ($relative -like "$pattern*" -or $_.Name -like $pattern) {
            return $false
        }
    }
    return $true
}

Compress-Archive -Path $files.FullName -DestinationPath $BundlePath -Force

Write-Host "Preparing EC2 target..."
ssh -i $KeyPath "$User@$HostName" "sudo mkdir -p $RemoteDir && sudo chown -R $User:www-data $RemoteDir"

Write-Host "Uploading bundle..."
scp -i $KeyPath $BundlePath "$User@$HostName`:/tmp/vectorless-rag-deploy.zip"

Write-Host "Extracting and installing..."
ssh -i $KeyPath "$User@$HostName" "cd $RemoteDir && rm -rf app static deploy pdf *.py *.txt *.toml *.lock Dockerfile README.md .dockerignore .env.example .gitignore .python-version vectorlessrage.ipynb && unzip -o /tmp/vectorless-rag-deploy.zip -d $RemoteDir && bash deploy/ec2/setup-ubuntu.sh"

Write-Host ""
Write-Host "Deployment files are installed."
Write-Host "Now SSH into EC2 and add your real keys:"
Write-Host "  ssh -i $KeyPath $User@$HostName"
Write-Host "  sudo nano /etc/vectorless-rag.env"
Write-Host "  sudo systemctl enable --now vectorless-rag"
Write-Host ""
Write-Host "Open: http://$HostName"

