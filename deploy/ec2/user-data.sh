#!/usr/bin/env bash
set -euo pipefail

apt-get update
apt-get install -y git python3 python3-venv python3-pip nginx

APP_DIR="/opt/vectorless-rag"
REPO_URL="REPLACE_WITH_YOUR_GIT_REPO_URL"

if [[ "$REPO_URL" == "REPLACE_WITH_YOUR_GIT_REPO_URL" ]]; then
  echo "Set REPO_URL in user-data.sh before using this script." >/var/log/vectorless-rag-bootstrap.log
  exit 1
fi

git clone "$REPO_URL" "$APP_DIR"
chown -R ubuntu:www-data "$APP_DIR"

cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirement.txt

cat >/etc/vectorless-rag.env <<'EOF'
PAGEINDEX_API_KEY=replace_me
GROQ_API_KEY=replace_me
GROQ_MODEL=openai/gpt-oss-120b
UPLOAD_DIR=/opt/vectorless-rag/uploads
EOF

cp deploy/ec2/vectorless-rag.service /etc/systemd/system/vectorless-rag.service
systemctl daemon-reload

cp deploy/ec2/nginx-vectorless-rag.conf /etc/nginx/sites-available/vectorless-rag
ln -sf /etc/nginx/sites-available/vectorless-rag /etc/nginx/sites-enabled/vectorless-rag
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

echo "Edit /etc/vectorless-rag.env with real keys, then start vectorless-rag." >/var/log/vectorless-rag-bootstrap.log

