# Deploying TalentAI on AWS EC2 (Gunicorn + Nginx)

This step-by-step guide deploys **TalentAI** to a real public URL on **AWS EC2 (Ubuntu)** using the production configs in [deploy/](../deploy/).

---

## Step 1: Launch an EC2 Instance
1. Sign in to the **AWS Console** → **EC2** → **Launch instance**.
2. **Name**: `talentai-server`
3. **OS Image**: **Ubuntu Server 24.04 LTS** (64-bit x86)
4. **Instance type**: `t2.micro` or `t3.micro` (Free Tier eligible)
5. **Key pair**: Create a new key pair (`.pem`), e.g. `talentai-key.pem`, and download it safely.
6. **Network / Security Group** — allow these inbound rules:
   - **SSH (`22`)** → *My IP* (only your IP, for security)
   - **HTTP (`80`)** → *Anywhere (`0.0.0.0/0`)*
   - **HTTPS (`443`)** → *Anywhere (`0.0.0.0/0`)* *(for TLS once you add a domain)*
   *(Do **not** open port `5000` or `8000` — Nginx handles public traffic and proxies internally to Gunicorn.)*
7. **Storage**: `15–20 GB` gp3 SSD.
8. Click **Launch instance** and copy its **Public IPv4 address** (e.g., `13.201.XX.XX`).

---

## Step 2: Upload Your Project to EC2
From **Windows PowerShell** on your PC:

```powershell
# 1. Create a zip excluding .venv, instance, and caches (fastest way without GitHub)
cd C:\Users\dmani\.gemini\antigravity\scratch
tar --exclude=".venv" --exclude="instance" --exclude="__pycache__" --exclude=".pytest_cache" -czf talentai.tar.gz talentai

# 2. Copy archive to your EC2 instance (replace key path and public IP)
scp -i "C:\path\to\talentai-key.pem" talentai.tar.gz ubuntu@<EC2-PUBLIC-IP>:/tmp/
```

*(Alternatively, push the folder to GitHub — `.gitignore` is already configured — and run `git clone` on EC2.)*

---

## Step 3: Run the Automated Setup Script
SSH into your EC2 instance:

```powershell
ssh -i "C:\path\to\talentai-key.pem" ubuntu@<EC2-PUBLIC-IP>
```

Then run on Ubuntu:

```bash
sudo mkdir -p /opt/talentai
sudo tar -xzf /tmp/talentai.tar.gz -C /opt/
sudo bash /opt/talentai/deploy/setup_ec2.sh
```

*(If you already have a domain pointing to your EC2 IP, pass it as an argument: `sudo bash /opt/talentai/deploy/setup_ec2.sh talentai.yourdomain.com`.)*

The script automatically:
- Installs Python 3, venv, Nginx, and OpenSSL
- Creates a locked-down non-root `talentai` service user and `/var/lib/talentai/uploads`
- Installs Python dependencies (including `gunicorn`)
- Generates `/opt/talentai/.env` with a strong random `SECRET_KEY`
- Enables and starts **Gunicorn** via `systemd` (`talentai.service`)
- Configures and restarts **Nginx** (`nginx.conf`) with 6 MB upload limit, security headers, and static asset caching
- Verifies `http://127.0.0.1/health`

---

## Step 4: Create Your Production HR Admin Account
Replace the email and strong password with your own:

```bash
sudo -u talentai bash -c '
  set -a && source /opt/talentai/.env && set +a
  /opt/talentai/.venv/bin/python -c "
import os
from models.database import init_db, create_user
db = os.environ[\"DATABASE_PATH\"]
init_db(db)
u = create_user(db, \"HR Admin\", \"admin@yourdomain.com\", \"ChangeMeStrong!2026\", role=\"admin\")
print(\"Created admin:\", u[\"email\"])
"'
```

Now open **`http://<EC2-PUBLIC-IP>`** in Chrome, Edge, or any browser — your website is live worldwide!

---

## Step 5 (Recommended): Add a Custom Domain & Free HTTPS
1. Point your domain's DNS `A` record to `<EC2-PUBLIC-IP>` (using Route 53 or your registrar).
2. On EC2, install Certbot and enable HTTPS:
   ```bash
   sudo apt-get install -y certbot python3-certbot-nginx
   sudo certbot --nginx -d yourdomain.com
   ```
3. Turn on secure-only session cookies:
   ```bash
   sudo sed -i 's/SESSION_COOKIE_SECURE=false/SESSION_COOKIE_SECURE=true/' /opt/talentai/.env
   sudo systemctl restart talentai
   ```
4. Once HTTPS works, you can uncomment the `Strict-Transport-Security` header in `/etc/nginx/sites-available/talentai` and run `sudo nginx -t && sudo systemctl reload nginx`.

---

## Useful Operations & Troubleshooting
```bash
sudo systemctl status talentai          # Check Gunicorn status
sudo journalctl -u talentai -n 50       # View recent app logs
sudo tail -n 50 /var/log/nginx/error.log # View Nginx errors
sudo systemctl restart talentai         # Restart after code/env changes
```

### Cost & Production Tips
- **Save money**: Stop the EC2 instance from the AWS Console when you aren't demoing it (note: allocate an **Elastic IP** if you want the IP address to stay fixed across stops/starts).
- **Scaling upgrade path**: See [ARCHITECTURE.md](ARCHITECTURE.md) for migrating SQLite → **Amazon RDS PostgreSQL**, local uploads → **Amazon S3 (SSE-KMS)**, and the in-process `EventBus` → **EventBridge / SQS + Lambda**.
