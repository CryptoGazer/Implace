# Деплой демо на Vultr с доменом implace.xyz (Spaceship)

Что получится: один сервер Vultr во Франкфурте. На нём в Docker три контейнера:
- **Caddy** — HTTPS-сертификат Let's Encrypt, получает и продлевает его сам;
- **web** — экран Тимура, Next.js;
- **api** — FastAPI.

Всё приложение живёт на одном адресе: `https://implace.xyz` открывает экран, `https://implace.xyz/api/...` уходит в API. Поэтому вопросов с CORS нет, а cookie входа работает сама. База знаний — Neon, ветка `demo` (Франкфурт, уже загружена: `snap-0002`). Модели — Nebius. На сервере ничего о пациентах не хранится.

```
iPad / ноутбук ──HTTPS──> implace.xyz (Vultr, Frankfurt)
                            ├─ Caddy :443 ── /api/* ──> api (FastAPI) ──> Neon demo (pgvector)
                            │                                         └──> Nebius (модели)
                            └──────────────── /    ──> web (Next.js)
```

Файлы: [deploy/](../deploy) — `api.Dockerfile`, `web.Dockerfile`, `docker-compose.yml`, `Caddyfile`, `env.production.example`.

---

## 0. Перед началом (один раз)

| Что | Зачем | Кто |
|---|---|---|
| Тимур вливает `timur` → `main` | Новый экран Implace пока только в `timur`. Деплоим `main` | Тимур |
| Сменить пароль Neon (Neon Console → проект → Roles → `neondb_owner` → Reset password) и обновить `.env` у всех | Старый пароль навсегда в истории git (`chat.md`, 03:29), а сервер смотрит в интернет | Паша |
| Создать учётки фармацевтов для демо | См. шаг 5 | Паша |
| SSH-ключ на Mac: `ls ~/.ssh/id_ed25519.pub`, если нет — `ssh-keygen -t ed25519` | Вход на сервер без пароля | Паша |

---

## 1. Сервер на Vultr

1. [my.vultr.com](https://my.vultr.com) → **Deploy +** → **Deploy New Server**.
2. **Type:** Cloud Compute (Shared CPU), **Regular Performance** хватит.
3. **Location:** Europe → **Frankfurt** (там же Neon: запросы к базе ~0,1 с).
4. **Image:** Ubuntu **24.04 LTS** x64.
5. **Plan:** **2 GB RAM**, 1–2 vCPU, около $10–15/мес — точная цена видна в панели. Платится из твоих $90 кредитов.
   - Тариф за $2,50 — только IPv6 и 0,5 GB. iPad в Wi-Fi площадки может не иметь IPv6, а на 0,5 GB не соберётся Next.js. Не подходит.
6. **SSH Keys:** Add New → вставить содержимое `~/.ssh/id_ed25519.pub`.
7. **Additional features:** IPv6 можно включить; Auto Backups — по желанию (+20% к цене).
8. **Hostname:** `implace` → **Deploy Now**. Через 1–2 минуты на странице сервера будет **IPv4-адрес**: дальше это `<IP>`.
9. Брандмауэр Vultr (по желанию, второй слой): **Network → Firewall → Add Firewall Group**. Правила: TCP 22 (лучше только со своего IP), TCP 80, TCP 443, UDP 443. Привязать группу к серверу.

## 2. Домен на Spaceship → сервер

1. [spaceship.com](https://www.spaceship.com) → **Launchpad → Domain Manager** → `implace.xyz`.
2. Nameservers должны быть Spaceship (по умолчанию). Если меняли на чужие — записи надо делать у того провайдера.
3. **Advanced DNS** → **DNS records → Custom records → Add record**:

   | Type | Host | Value | TTL |
   |---|---|---|---|
   | A | `@` | `<IP>` | 5 min |
   | A | `www` | `<IP>` | 5 min |
   | AAAA (если включили IPv6) | `@` | IPv6 сервера | 5 min |

   Если там уже есть A-, AAAA- или URL-redirect записи «парковки» Spaceship для `@` и `www` — удалить их. Иначе Let's Encrypt может попасть не туда.
4. Проверка с Mac (обычно минуты, в худшем случае до 48 ч): `dig +short implace.xyz` → должен показать `<IP>`.

Справка Spaceship: [DNS-записи](https://www.spaceship.com/knowledgebase/dns-records-types/), [свои nameservers](https://www.spaceship.com/knowledgebase/connect-domain-custom-nameservers/).

## 3. Подготовка сервера

```bash
ssh root@<IP>

# Обновления и пользователь для деплоя
apt update && apt -y upgrade
adduser --disabled-password --gecos "" deploy
usermod -aG sudo deploy
mkdir -p /home/deploy/.ssh && cp ~/.ssh/authorized_keys /home/deploy/.ssh/ && chown -R deploy:deploy /home/deploy/.ssh
echo "deploy ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/deploy

# Вход только по ключу
sed -i 's/^#\?PasswordAuthentication .*/PasswordAuthentication no/; s/^#\?PermitRootLogin .*/PermitRootLogin prohibit-password/' /etc/ssh/sshd_config
systemctl restart ssh

# Брандмауэр
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable

# Swap 2 GB: сборке Next.js нужна память
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab

# Docker Engine + compose (официальный репозиторий Docker для Ubuntu)
apt -y install ca-certificates curl
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" > /etc/apt/sources.list.d/docker.list
apt update && apt -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
usermod -aG docker deploy
exit
```

Дальше работаем пользователем `deploy`: `ssh deploy@<IP>`.

## 4. Код на сервере

Репозиторий приватный, поэтому серверу нужен ключ только на чтение (deploy key):

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/github_implace
cat ~/.ssh/github_implace.pub
```

GitHub → репозиторий → **Settings → Deploy keys → Add deploy key**. Вставить ключ, галочку «Allow write access» **не** ставить.

```bash
printf 'Host github.com\n  IdentityFile ~/.ssh/github_implace\n' >> ~/.ssh/config
sudo mkdir -p /opt/implace && sudo chown deploy:deploy /opt/implace
git clone git@github.com:CryptoGazer/PivoTAgencyProject.git /opt/implace
cd /opt/implace && git log --oneline -1
```

## 5. Секреты

Учётки фармацевтов создаются **на твоём Mac**: пароль спрашивается скрыто и никуда не уходит.

```bash
cd services/api
.venv/bin/python -m app.auth hash apotheke-demo   # → строка apotheke-demo:pbkdf2:600000:…
.venv/bin/python -m app.auth secret               # → AUTH_SECRET
```

Несколько учёток — через запятую в `AUTH_USERS`. Логином может быть и GLN, например `7601000000000`.

На сервере:

```bash
cd /opt/implace/deploy
cp env.production.example .env.production
chmod 600 .env.production
nano .env.production
```

Заполнить:
- `NEBIUS_API_KEY`;
- `DATABASE_URL` — строка Neon **demo**, с новым паролем;
- `AUTH_USERS`, `AUTH_SECRET`;
- модели и таймауты, если в локальном `.env` они отличаются от значений по умолчанию.

Файл `deploy/.env.production` в `.gitignore`: в git он не попадёт.

## 6. Запуск

```bash
cd /opt/implace/deploy
docker compose up -d --build        # первая сборка 5–10 мин (Next.js)
docker compose ps                   # api, web, caddy — Up
docker compose logs -f caddy        # ждём "certificate obtained successfully" для implace.xyz
```

Если сборка упала, пришли лог `docker compose build 2>&1 | tail -50`: Dockerfile ещё не собирался на чистой машине.

## 7. Проверка

С Mac:

```bash
curl -s https://implace.xyz/api/health           # {"status":"ok","db":"ok","vector":true}
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://implace.xyz/api/parse \
  -H 'Content-Type: application/json' -d '{"question":"Grippe?","lang":"de"}'   # 401: без входа закрыто
```

В браузере: `https://implace.xyz` → экран входа (его делает Тимур) → вход демо-учёткой → «Grippe und Gürtelrose am selben Tag?» → ответ движка и цитата D01, стр. 43. Затем «Peut-on … grippe et zona le même jour ?» → цитата из французской редакции.

На iPad:
- **Без кода:** Safari → `https://implace.xyz` → «Поделиться» → «На экран Домой». Получается иконка, экран без адресной строки, вход сохраняется на 12 ч.
- **Оболочка SwiftUI (если будем делать):** открывает тот же адрес.

## 8. Обновление и откат

```bash
ssh deploy@<IP>
cd /opt/implace && git pull && cd deploy && docker compose up -d --build
```

- **Откат кода:** `git checkout <коммит>` и та же команда.
- **Откат базы знаний** (с Mac, без пересборки): `DATABASE_URL=<demo> .venv/bin/python -m kb.ingest --activate snap-0001`.
- **Новая версия документа:** с Mac `cd services/api && DATABASE_URL=<demo> .venv/bin/python -m kb.ingest --candidate`, затем eval (`eval_rag.py --snapshot snap-NNNN`) и `--activate snap-NNNN`.

## 9. Бэкап базы

С Mac, клиентом Postgres 18 из Docker (локальный Postgres не трогаем):

```bash
docker run --rm -v "$PWD":/out postgres:18 pg_dump "<строка demo>" -Fc -f /out/demo-$(date +%Y%m%d).dump
```

## 10. Безопасность и деньги

- **Вход защищает API, а не только страницу.** Без cookie любой `/api/*`, кроме `/api/health`, отвечает 401, так что чужие не потратят кредиты Nebius.
- **Секреты только в `.env.production` на сервере** (chmod 600) и в твоём локальном `.env`. Никогда не в git и не в чат.
- **После хакатона:** Vultr → сервер → **Destroy**, чтобы кредиты не уходили. Затем сменить пароль Neon и `AUTH_SECRET`.
- **Перед публикацией репозитория:** сменить пароль Neon и вычистить `data/` и пароль из истории git.

## 11. Если что-то не так

| Симптом | Причина и что делать |
|---|---|
| Caddy: `challenge failed` | DNS ещё не указывает на `<IP>` (`dig +short implace.xyz`), остались записи парковки Spaceship, или закрыты порты 80/443 (ufw, брандмауэр Vultr) |
| Экран открылся, но запросы падают | `docker compose logs api`; чаще всего пустой `NEBIUS_API_KEY` или `DATABASE_URL` |
| 503 «Language model unavailable» | Nebius не ответил обеим моделям. Повторить. Если повторяется — проверить ключ и баланс |
| 401 после входа | `AUTH_COOKIE_SECURE=true` требует HTTPS. Заходить по `https://`, не по IP |
| Сборка web падает по памяти | Нет swap (шаг 3) или план 1 GB |
| Ответ «в документах нет» на всё | `DATABASE_URL` смотрит не в `demo` или снимок не активен (`kb.ingest --activate`) |

Цены Vultr сверял по [vultr.com/pricing](https://www.vultr.com/pricing/): точную цену 2 GB во Франкфурте покажет панель при создании сервера.
