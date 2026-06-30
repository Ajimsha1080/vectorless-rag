#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/opt/vectorless-rag"
APP_USER="ubuntu"

if [[ ! -d "$APP_DIR" ]]; then
  echo "Expected app directory at $APP_DIR"
  echo "Clone or copy the project there first, then run this script."
  exit 1
fi

sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip nginx

cd "$APP_DIR"

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirement.txt

sudo mkdir -p /var/log/vectorless-rag
sudo chown -R "$APP_USER":www-data "$APP_DIR" /var/log/vectorless-rag

if [[ ! -f /etc/vectorless-rag.env ]]; then
  sudo tee /etc/vectorless-rag.env >/dev/null <<'EOF'
PAGEINDEX_API_KEY=replace_me
GROQ_API_KEY=replace_me
GROQ_MODEL=openai/gpt-oss-120b
UPLOAD_DIR=/opt/vectorless-rag/uploads
EOF
  echo "Created /etc/vectorless-rag.env. Edit it with real API keys before starting."
fi

sudo cp deploy/ec2/vectorless-rag.service /etc/systemd/system/vectorless-rag.service
sudo systemctl daemon-reload

sudo cp deploy/ec2/nginx-vectorless-rag.conf /etc/nginx/sites-available/vectorless-rag
sudo ln -sf /etc/nginx/sites-available/vectorless-rag /etc/nginx/sites-enabled/vectorless-rag
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx

echo "Setup complete."
echo "Edit /etc/vectorless-rag.env, then run:"
echo "  sudo systemctl enable --now vectorless-rag"

