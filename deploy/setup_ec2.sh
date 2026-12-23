#!/usr/bin/env bash
# Automated Ubuntu 22.04 / 24.04 EC2 setup script for TalentAI (Gunicorn + Nginx + systemd).
# Usage (from /opt/talentai on the EC2 instance):
#   chmod +x deploy/setup_ec2.sh
#   sudo bash deploy/setup_ec2.sh
set -euo pipefail

APP_DIR="/opt/talentai"
DATA_DIR="/var/lib/talentai"
APP_USER="talentai"
DOMAIN="${1:-_}"

echo "[1/7] Installing system packages..."
apt-get update -y
apt-get install -y python3 python3-venv python3-pip nginx openssl

echo "[2/7] Creating service user and persistent data directories..."
if ! id -u "$APP_USER" >/dev/null 2>&1; then
    useradd --system --no-create-home --shell /usr/sbin/nologin "$APP_USER"
fi
mkdir -p "$DATA_DIR/uploads"
chown -R "$APP_USER":www-data "$DATA_DIR"
chmod 750 "$DATA_DIR" "$DATA_DIR/uploads"

echo "[3/7] Setting up Python virtual environment & dependencies..."
cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "[4/7] Creating production .env (if missing)..."
if [ ! -f "$APP_DIR/.env" ]; then
    SECRET_KEY="$(openssl rand -hex 32)"
    cat > "$APP_DIR/.env" <<EOF
FLASK_ENV=production
SECRET_KEY=${SECRET_KEY}
DATABASE_PATH=${DATA_DIR}/talentai.db
UPLOAD_FOLDER=${DATA_DIR}/uploads
MAX_UPLOAD_BYTES=5242880
# Set to 'true' once HTTPS / TLS is enabled via Certbot or an ALB.
SESSION_COOKIE_SECURE=false
CSRF_ENABLED=true
SEED_DEFAULT_USERS=false
EOF
    chown root:"$APP_USER" "$APP_DIR/.env"
    chmod 640 "$APP_DIR/.env"
    echo "    Generated $APP_DIR/.env with a random SECRET_KEY."
fi

chown -R "$APP_USER":www-data "$APP_DIR"

echo "[5/7] Installing and starting Gunicorn systemd service..."
cp "$APP_DIR/deploy/talentai.service" /etc/systemd/system/talentai.service
systemctl daemon-reload
systemctl enable talentai
systemctl restart talentai

echo "[6/7] Configuring Nginx reverse proxy..."
cp "$APP_DIR/deploy/nginx.conf" /etc/nginx/sites-available/talentai
sed -i "s/server_name talentai.example.com;/server_name ${DOMAIN};/" /etc/nginx/sites-available/talentai
ln -sf /etc/nginx/sites-available/talentai /etc/nginx/sites-enabled/talentai
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl restart nginx

echo "[7/7] Checking health endpoint..."
sleep 2
curl -fsS http://127.0.0.1/health && echo ""
echo ""
echo "TalentAI is deployed! Next steps:"
echo "  1. Create your HR Admin account:"
echo "     sudo -u ${APP_USER} bash -c 'set -a && source ${APP_DIR}/.env && set +a && ${APP_DIR}/.venv/bin/python -c \"from models.database import init_db, create_user; import os; db=os.environ[\\\"DATABASE_PATH\\\"]; init_db(db); create_user(db, \\\"HR Admin\\\", \\\"admin@yourdomain.com\\\", \\\"YourStrongPass!123\\\", role=\\\"admin\\\")\"'"
echo "  2. Open http://<EC2-PUBLIC-IP> in your browser."
echo "  3. Optional HTTPS: attach a domain, run 'sudo certbot --nginx -d yourdomain.com', then set SESSION_COOKIE_SECURE=true in ${APP_DIR}/.env and run 'sudo systemctl restart talentai'."
