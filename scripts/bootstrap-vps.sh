#!/usr/bin/env bash
# One-time setup on a fresh Ubuntu VPS (after OS reinstall).
# Run on server as root: bash /opt/okihit/scripts/bootstrap-vps.sh
set -euo pipefail

DOMAIN="${APP_DOMAIN:-example.com}"
APP_DIR="${APP_DIR:-/opt/okihit}"

echo "==> Bootstrap OKiHit VPS (${DOMAIN})"

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ca-certificates curl gnupg nginx certbot python3-certbot-nginx

if ! command -v docker >/dev/null 2>&1; then
	echo "==> Installing Docker..."
	apt-get install -y -qq docker.io docker-compose-v2
	systemctl enable --now docker
fi

if [[ ! -f /swapfile ]]; then
	echo "==> Adding 2G swap..."
	fallocate -l 2G /swapfile
	chmod 600 /swapfile
	mkswap /swapfile
	swapon /swapfile
	grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

mkdir -p "$APP_DIR" /var/www/html

_nginx_template="${APP_DIR}/deploy/nginx.conf.example"
if [[ -f "$_nginx_template" ]]; then
	echo "==> Nginx site config..."
	sed "s/YOUR_DOMAIN/${DOMAIN}/g" "$_nginx_template" > "/etc/nginx/sites-available/${DOMAIN}"
	ln -sf "/etc/nginx/sites-available/${DOMAIN}" /etc/nginx/sites-enabled/
	rm -f /etc/nginx/sites-enabled/default
fi

if [[ ! -f "/etc/letsencrypt/live/${DOMAIN}/fullchain.pem" ]]; then
	echo "==> Obtaining Let's Encrypt certificate (nginx must be able to serve :80)..."
	# Temporary HTTP-only proxy so certbot can validate and API works after deploy
	cat > "/etc/nginx/sites-available/${DOMAIN}" << EOF
server {
    listen 80;
    listen [::]:80;
    server_name ${DOMAIN} www.${DOMAIN};

    location /.well-known/acme-challenge/ {
        root /var/www/html;
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 120s;
    }
}
EOF
	ln -sf "/etc/nginx/sites-available/${DOMAIN}" /etc/nginx/sites-enabled/
	rm -f /etc/nginx/sites-enabled/default
	nginx -t
	systemctl enable nginx
	systemctl reload nginx
	certbot --nginx -d "${DOMAIN}" -d "www.${DOMAIN}" --non-interactive --agree-tos -m "admin@${DOMAIN}" --redirect || true
	if [[ -f "$_nginx_template" ]]; then
		sed "s/YOUR_DOMAIN/${DOMAIN}/g" "$_nginx_template" > "/etc/nginx/sites-available/${DOMAIN}"
		nginx -t && systemctl reload nginx
	fi
else
	nginx -t && systemctl enable nginx && systemctl reload nginx
fi

echo "==> Bootstrap done."
echo "Next: deploy app (from Windows): .\\scripts\\deploy-from-local.ps1"
echo "Or on server: cd ${APP_DIR} && ./scripts/deploy-vps.sh"
