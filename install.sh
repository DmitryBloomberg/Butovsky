#!/usr/bin/env bash
# Установщик KYLT для Ubuntu: sudo bash install.sh
# Повторный запуск безопасен: Enter оставляет сохранённое значение.
set -euo pipefail

APP=/opt/kylt
ENV_FILE=/etc/kylt.env
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[32m  ✓ %s\033[0m\n' "$*"; }
warn() { printf '\033[33m  ! %s\033[0m\n' "$*"; }
die()  { printf '\033[31m  ✗ %s\033[0m\n' "$*" >&2; exit 1; }

# ---------- проверки значений ----------
v_token()  { [[ $1 =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]]; }
v_id()     { [[ $1 =~ ^[0-9]+$ ]]; }
v_any()    { [[ -n $1 ]]; }
v_pass()   { [[ ${#1} -ge 12 ]]; }
v_domain() { [[ $1 =~ ^([A-Za-z0-9-]+\.)+[A-Za-z]{2,}$ ]]; }
v_resend() { [[ -z $1 || $1 == re_* ]]; }
v_mail()   { [[ $1 =~ ^([^\<\>]+\<)?[^@\<\>[:space:]]+@[^@\<\>[:space:]]+\.[A-Za-z]{2,}\>?$ ]]; }

# Разбирает ссылку входа: https://panel.site.com/auth/login?КЛЮЧ=ЗНАЧЕНИЕ
# Результат: REMNAWAVE_URL и REMNAWAVE_COOKIE
parse_panel() {
  local in=${1//[[:space:]]/} query="" base
  [[ $in == *://* ]] || in="https://$in"
  [[ $in == https://* || $in == http://* ]] || return 1
  in=${in%%#*}
  [[ $in == *\?* ]] && query=${in#*\?}
  base=${in%%\?*}; base=${base%/}
  base=${base%/auth/login}; base=${base%/auth}; base=${base%/}
  [[ $base =~ ^https?://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._~/-]*)?$ ]] || return 1
  query=${query%%&*}
  [[ -z $query || $query =~ ^[^=\;]+=[^\;]+$ ]] || return 1
  REMNAWAVE_URL=$base
  REMNAWAVE_COOKIE=$query
}

# ask ПЕРЕМЕННАЯ "Вопрос" проверка "Подсказка" [secret]
ask() {
  local var=$1 text=$2 check=$3 hint=$4 secret=${5:-} old=${!1:-} val shown
  while true; do
    shown=""
    if [[ -n $old ]]; then
      if [[ -n $secret ]]; then shown=" [сохранено]"; else shown=" [$old]"; fi
    fi
    if [[ -n $secret ]]; then
      read -rsp "$text$shown: " val; echo
    else
      read -rp "$text$shown: " val
    fi
    val="${val#"${val%%[![:space:]]*}"}"; val="${val%"${val##*[![:space:]]}"}"
    val=${val:-$old}
    "$check" "$val" && break
    warn "$hint"
  done
  printf -v "$var" '%s' "$val"
}

load_saved() {
  [[ -f $ENV_FILE ]] || return 0
  local k v
  while IFS='=' read -r k v; do
    case $k in
      BOT_TOKEN|ADMIN_ID|PLATEGA_MERCHANT_ID|PLATEGA_SECRET|ADMIN_PASSWORD|REMNAWAVE_URL|REMNAWAVE_TOKEN|REMNAWAVE_COOKIE|REMNAWAVE_SQUADS|RESEND_API_KEY|MAIL_FROM|PUBLIC_URL)
        v=${v#\"}; v=${v%\"}
        v=$(printf '%s' "$v" | sed 's/\\\(.\)/\1/g')
        printf -v "$k" '%s' "$v" ;;
    esac
  done < "$ENV_FILE"
  ok "Найдены прошлые настройки: Enter, чтобы оставить"
}

check_panel() {
  local body
  body=$(curl -sS -m 20 -H "Authorization: Bearer $REMNAWAVE_TOKEN" -H "Cookie: $REMNAWAVE_COOKIE" \
    -H "X-Forwarded-For: 127.0.0.1" -H "X-Forwarded-Proto: https" \
    -w '\n%{http_code}' "$REMNAWAVE_URL/api/internal-squads") || return 1
  local code=${body##*$'\n'}
  [[ $code == 200 && $body == *'"response"'* ]] && return 0
  warn "Панель ответила кодом $code, но не данными API"
  return 1
}

save_env() {
  local v val
  ( umask 077
    for v in BOT_TOKEN ADMIN_ID PLATEGA_MERCHANT_ID PLATEGA_SECRET ADMIN_PASSWORD REMNAWAVE_URL \
             REMNAWAVE_TOKEN REMNAWAVE_COOKIE REMNAWAVE_SQUADS RESEND_API_KEY MAIL_FROM PUBLIC_URL; do
      val=${!v-}; val=${val//\\/\\\\}; val=${val//\"/\\\"}
      printf '%s="%s"\n' "$v" "$val"
    done > "$ENV_FILE"
    printf 'KYLT_DATA_DIR=%s/data\n' "$APP" >> "$ENV_FILE" )
}

main() {
  [[ $EUID == 0 ]] || die "Запустите через sudo"
  [[ -f $SRC/bot/bot.py ]] || die "Запускайте из папки проекта"
  trap 'printf "\n\033[31m  ✗ Ошибка в строке %s. Исправьте и запустите ещё раз.\033[0m\n" "$LINENO"' ERR
  load_saved

  say "1/5 Базовые пакеты"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -yqq python3-venv nginx certbot python3-certbot-nginx curl rsync >/dev/null
  ok "Установлены"

  say "2/5 Настройки (секреты при вводе не видны)"
  ask BOT_TOKEN "Токен бота от @BotFather" v_token "Формат: 123456:ABC..." secret
  ask ADMIN_ID "Ваш Telegram ID" v_id "Только цифры"
  ask PLATEGA_MERCHANT_ID "Platega Merchant ID" v_any "Поле обязательно"
  ask PLATEGA_SECRET "Platega Secret" v_any "Поле обязательно" secret

  local DOMAIN=${PUBLIC_URL:-}; DOMAIN=${DOMAIN#https://}
  while true; do
    ask DOMAIN "Домен сайта" v_any "Поле обязательно"
    DOMAIN=${DOMAIN#http://}; DOMAIN=${DOMAIN#https://}; DOMAIN=${DOMAIN%%/*}
    v_domain "$DOMAIN" && break
    warn "Пример: butovsky.xyz"; DOMAIN=""
  done
  PUBLIC_URL="https://$DOMAIN"
  getent ahostsv4 "$DOMAIN" >/dev/null || warn "DNS для $DOMAIN пока не отвечает, SSL может не выпуститься"

  ask ADMIN_PASSWORD "Пароль веб-админки (от 12 символов)" v_pass "Минимум 12 символов" secret
  ask RESEND_API_KEY "API-ключ Resend (Enter, если письма не нужны)" v_resend "Ключ начинается с re_" secret
  if [[ -n $RESEND_API_KEY ]]; then
    ask MAIL_FROM "Отправитель, например VPN <key@$DOMAIN>" v_mail "Нужен email, а не домен: VPN <key@$DOMAIN>"
  else
    MAIL_FROM=""
  fi

  local link saved
  while true; do
    saved=""; [[ -n ${REMNAWAVE_URL:-} ]] && saved=" [Enter = $REMNAWAVE_URL]"
    read -rp "Полная ссылка входа в панель$saved: " link
    if [[ -n $link ]]; then
      parse_panel "$link" || { warn "Пример: https://panel.site.com/auth/login?КЛЮЧ=ЗНАЧЕНИЕ"; continue; }
    elif [[ -z ${REMNAWAVE_URL:-} ]]; then
      continue
    fi
    ask REMNAWAVE_TOKEN "API-токен Remnawave" v_any "Поле обязательно" secret
    check_panel && { ok "Панель подключена: $REMNAWAVE_URL"; break; }
    warn "Нет связи с панелью. Проверьте ссылку и токен"
    REMNAWAVE_TOKEN=""
  done
  read -rp "UUID сквадов через запятую [${REMNAWAVE_SQUADS:-все}] ('-' = все): " link
  [[ $link == - ]] && REMNAWAVE_SQUADS="" || REMNAWAVE_SQUADS=${link:-${REMNAWAVE_SQUADS:-}}
  save_env
  ok "Настройки сохранены в $ENV_FILE"

  say "3/5 Node.js и сборка сайта (несколько минут)"
  if ! command -v node >/dev/null || (( $(node -p 'process.versions.node.split(".")[0]') < 20 )); then
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null
    apt-get install -yqq nodejs >/dev/null
  fi
  # сборке React нужно около 2 ГБ памяти
  local mem
  mem=$(awk '/^(MemTotal|SwapTotal)/{s+=$2} END{print int(s/1024)}' /proc/meminfo)
  if (( mem < 3000 )) && [[ ! -e /swapfile ]]; then
    warn "Мало памяти (${mem} МБ), добавляю swap 2 ГБ"
    fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile \
      && echo '/swapfile none swap sw 0 0' >> /etc/fstab || warn "Swap создать не удалось"
  fi
  id kylt &>/dev/null || useradd -r -d $APP kylt
  mkdir -p $APP/data
  rsync -a --exclude .git --exclude node_modules --exclude data --exclude venv "$SRC"/ $APP/
  (cd $APP/web/app && npm ci --no-audit --no-fund --loglevel=error \
     && GENERATE_SOURCEMAP=false NODE_OPTIONS=--max-old-space-size=2048 npm run build)
  ok "Сайт собран"

  say "4/5 Бот"
  python3 -m venv $APP/venv
  $APP/venv/bin/pip install -q -r $APP/bot/requirements.txt
  chown -R kylt:kylt $APP
  cat > /etc/systemd/system/kylt.service <<UNIT
[Unit]
Description=KYLT bot and site
After=network-online.target
Wants=network-online.target
[Service]
User=kylt
WorkingDirectory=$APP/bot
EnvironmentFile=$ENV_FILE
ExecStart=$APP/venv/bin/python bot.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  systemctl enable -q kylt
  systemctl restart kylt

  say "5/5 Nginx и SSL"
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
  nginx -t -q
  systemctl reload nginx
  certbot --nginx -d "$DOMAIN" --redirect --keep-until-expiring \
    || warn "SSL не выпущен: проверьте A-запись и порты 80/443, затем запустите снова"

  sleep 3
  systemctl is-active -q kylt || { journalctl -u kylt -n 20 --no-pager; die "Бот не запустился"; }
  say "Готово"
  echo "Сайт:    https://$DOMAIN"
  echo "Админка: https://$DOMAIN/admin"
  echo "Логи:    journalctl -u kylt -f"
}

[[ ${BASH_SOURCE[0]} != "$0" ]] || main "$@"
