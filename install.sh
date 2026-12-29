#!/usr/bin/env bash
# Установщик для Ubuntu 22.04/24.04: sudo bash install.sh
set -euo pipefail
[ "$EUID" = 0 ] || { echo "Запустите через sudo"; exit 1; }
SRC="$(cd "$(dirname "$0")" && pwd)"; APP=/opt/kylt
ask() { local v; read -rp "$1: " v; printf '%s' "$v"; }
BOT_TOKEN=$(ask "Токен бота от @BotFather")
ADMIN_ID=$(ask "Ваш Telegram ID")
PLATEGA_MERCHANT_ID=$(ask "Platega Merchant ID")
PLATEGA_SECRET=$(ask "Platega Secret")
DOMAIN=$(ask "Домен сайта без https:// (A-запись уже на этот сервер)")
ADMIN_PASSWORD=$(ask "Пароль веб-админки (от 12 символов)")
[ ${#ADMIN_PASSWORD} -ge 12 ] || { echo "Слишком короткий пароль"; exit 1; }

RESEND_API_KEY=$(ask "API-ключ Resend (Enter, если письма не нужны)")
MAIL_FROM=$(ask "Отправитель на проверенном домене, например VPN <key@example.com>")

apt-get update -q && apt-get install -yq python3-venv nginx certbot python3-certbot-nginx curl rsync

while true; do
  REMNAWAVE_URL=$(ask "Адрес панели Remnawave (https://panel.example.com)"); REMNAWAVE_URL=${REMNAWAVE_URL%/}
  REMNAWAVE_TOKEN=$(ask "API-токен Remnawave")
  REMNAWAVE_COOKIE=$(ask "Cookie защиты ИМЯ=ЗНАЧЕНИЕ (Enter, если нет)")
  curl -fsS -m 20 -o /dev/null -H "Authorization: Bearer $REMNAWAVE_TOKEN" -H "Cookie: $REMNAWAVE_COOKIE" \
    -H "X-Forwarded-For: 127.0.0.1" -H "X-Forwarded-Proto: https" "$REMNAWAVE_URL/api/internal-squads" \
    && { echo "Панель подключена"; break; } || echo "Нет связи с панелью, проверьте данные"
done
REMNAWAVE_SQUADS=$(ask "UUID сквадов через запятую (Enter = все)")

if ! command -v node >/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 20 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && apt-get install -yq nodejs
fi
id kylt &>/dev/null || useradd -r -d $APP kylt
mkdir -p $APP/data
rsync -a --exclude .git --exclude node_modules --exclude data "$SRC"/ $APP/
(cd $APP/web/app && npm ci && npm run build)
python3 -m venv $APP/venv && $APP/venv/bin/pip install -q -r $APP/bot/requirements.txt
chown -R kylt:kylt $APP

umask 077
for v in BOT_TOKEN ADMIN_ID PLATEGA_MERCHANT_ID PLATEGA_SECRET ADMIN_PASSWORD REMNAWAVE_URL \
         REMNAWAVE_TOKEN REMNAWAVE_COOKIE REMNAWAVE_SQUADS RESEND_API_KEY MAIL_FROM; do
  val=${!v//\\/\\\\}; printf '%s="%s"\n' "$v" "${val//\"/\\\"}"
done > /etc/kylt.env
printf 'PUBLIC_URL=https://%s\nKYLT_DATA_DIR=%s/data\n' "$DOMAIN" "$APP" >> /etc/kylt.env
umask 022

cat > /etc/systemd/system/kylt.service <<UNIT
[Unit]
Description=KYLT bot and site
After=network-online.target
Wants=network-online.target
[Service]
User=kylt
WorkingDirectory=$APP/bot
EnvironmentFile=/etc/kylt.env
ExecStart=$APP/venv/bin/python bot.py
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/nginx/sites-available/kylt <<NGINX
server {
  listen 80;
  server_name $DOMAIN;
  location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host \$host;
    proxy_set_header X-Real-IP \$remote_addr;
  }
}
NGINX
ln -sf /etc/nginx/sites-available/kylt /etc/nginx/sites-enabled/kylt
nginx -t && systemctl reload nginx
certbot --nginx -d "$DOMAIN" --redirect
systemctl daemon-reload && systemctl enable kylt && systemctl restart kylt
echo "Готово: https://$DOMAIN , админка https://$DOMAIN/admin , логи: journalctl -u kylt -f"
