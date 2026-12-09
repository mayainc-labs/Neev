#!/usr/bin/env bash
# First setup of the dev server (Amazon Linux 2023, arm64). Run one time through SSM, as root:
#   bootstrap.sh <domain> [email]   (the repository is already in /srv/neev/app)
# <domain> is the real name, or the free address <ip with dashes>.sslip.io.
# It installs Docker, the compose plugin, Nginx, certbot, and the nightly backup timer.
set -euo pipefail
DOMAIN="${1:?usage: bootstrap.sh <domain> [email]}"
EMAIL="${2:-}"
APP=/srv/neev/app

dnf install -y -q docker nginx python3-pip cronie
systemctl enable --now docker
mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL "https://github.com/docker/compose/releases/download/v2.39.4/docker-compose-linux-aarch64" \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose

python3 -m venv /opt/certbot
/opt/certbot/bin/pip install -q certbot certbot-nginx
ln -sf /opt/certbot/bin/certbot /usr/local/bin/certbot

mkdir -p /srv/neev/pgdata /var/www/certbot
sed "s/__DOMAIN__/$DOMAIN/" "$APP/infra/deploy/nginx/neev.conf" > /etc/nginx/conf.d/neev.conf
systemctl enable --now nginx
nginx -t && systemctl reload nginx
if [ -n "$EMAIL" ]; then CONTACT=(-m "$EMAIL"); else CONTACT=(--register-unsafely-without-email); fi
certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos "${CONTACT[@]}" --redirect
echo "0 3 * * * root /usr/local/bin/certbot renew --quiet --deploy-hook 'systemctl reload nginx'" > /etc/cron.d/certbot

install -m 755 "$APP/infra/backup/pg-backup.sh" /usr/local/bin/neev-pg-backup
install -m 644 "$APP/infra/backup/neev-pg-backup.service" /etc/systemd/system/
install -m 644 "$APP/infra/backup/neev-pg-backup.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now neev-pg-backup.timer crond
echo "Bootstrap done"
