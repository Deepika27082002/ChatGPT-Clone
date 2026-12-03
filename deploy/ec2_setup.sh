#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

echo "==> Updating system packages..."
sudo apt-get update -y
sudo apt-get install -y python3-venv python3-pip nginx

# Add swap on small instances (e.g., 1 GB t3.micro) so pip installs don't OOM
if ! swapon --show | grep -q '/swapfile'; then
    echo "==> Creating 2G swapfile..."
    sudo fallocate -l 2G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
    sudo swapon /swapfile
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "==> Creating Python virtual environment..."
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

mkdir -p data uploads chroma_db

if [ ! -f .env ]; then
    cp .env.example .env
    echo "==> Created .env from .env.example. Fill in your API keys before starting the service!"
fi

echo "==> Setup complete."
echo "Next:"
echo "  1. Edit $APP_DIR/.env with your API keys."
echo "  2. Install systemd service: sudo cp deploy/chatgpt-clone.service /etc/systemd/system/"
echo "  3. Start service: sudo systemctl daemon-reload && sudo systemctl enable --now chatgpt-clone"
