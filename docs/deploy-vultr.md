# Деплой демо на Vultr с доменом implace.xyz (Spaceship)

Что получится: один сервер Vultr во Франкфурте. На нём в Docker три контейнера:
- **Caddy** — HTTPS-сертификат Let's Encrypt, получает и продлевает его сам;
- **web** — экран Тимура, Next.js;
- **api** — FastAPI.

Всё приложение живёт на одном адресе: `https://implace.xyz` открывает экран, `https://implace.xyz/api/...` уходит в API. Поэтому вопросов с CORS нет, а cookie входа работает сама. База знаний — Neon, ветка `demo` (Франкфурт, уже загружена: `snap-0003`). Модели — Nebius. На сервере ничего о пациентах не хранится.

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
| `main` содержит всё (PR #14, `b74aaa8` и новее) | Деплоим только `main` | готово |
| Сменить пароль Neon: Neon Console → проект → **Branches** → `demo` → **Roles** → `neondb_owner` → **Reset password**. Обновить `DATABASE_URL` в `.env` у всех | Старый пароль навсегда в истории git, а сервер смотрит в интернет | Паша |
| Учётки фармацевтов для демо | Шаг 5 | Паша |
| SSH-ключ на Mac: `ls ~/.ssh/id_ed25519.pub`; если нет — `ssh-keygen -t ed25519` | Вход на сервер без пароля | Паша |

---

## 1. Сервер на Vultr (экраны портала на декабрь 2026)

**1.1. Брандмауэр — создать заранее, чтобы выбрать его при создании сервера.**

1. [my.vultr.com](https://my.vultr.com) → левое меню **Network** → **Firewall Groups** → **Create Firewall Group**.
2. **Name:** `implace-web` → **Add Firewall Group**.
3. Открыть группу → в **Inbound IPv4 Rules** нажимать **Add Rule** для каждого правила:

   | Protocol | Port | Source | Notes |
   |---|---|---|---|
   | SSH (TCP 22) | 22 | твой IP (`curl -4 ifconfig.me` на Mac) или Anywhere | SSH |
   | TCP | 80 | Anywhere (0.0.0.0/0) | Let's Encrypt и редирект на HTTPS |
   | TCP | 443 | Anywhere | HTTPS |
   | UDP | 443 | Anywhere | HTTP/3 (необязательно) |

   Если включаешь IPv6 (шаг 1.2), те же правила добавить в **Inbound IPv6 Rules**. Пока в группе нет ни одного правила, она ничего не фильтрует.

**1.2. Сервер.**

1. **Compute** → **Instances** → **Create Instance +** (или синяя кнопка **Deploy +** вверху справа).
2. **Тип:** **Dedicated CPU** или **Shared CPU**. Нагрузка у нас маленькая (модели работают в Nebius), но сборке Next.js нужно 2–3 GB памяти.
   - **Рекомендую: Dedicated CPU → Plan Selection → VX1 → `vx1-g-2c-8g`** (2 vCPU, 8 GB, около $0,06/ч ≈ $1,5 в сутки). Процессор не делится с соседями, памяти хватает на сборку без swap.
   - Дешевле: **Dedicated CPU → General Purpose → `voc-g-1c-4gb-30s`** ($30/мес, 1 vCPU, 4 GB): соберётся, но медленнее.
   - Ещё дешевле: **Shared CPU**, 2 vCPU / 4 GB (категории **Cloud Compute**, **High Frequency** или **High Performance**). Хватит, но CPU делится с соседями. Планы 0,5–1 GB не подходят.
   - Деньги списываются по часам из кредитов. После хакатона — **Destroy** (раздел 10).
3. **Location:** **Frankfurt, DE (EMEA)**, не Amsterdam. Neon `demo` тоже во Франкфурте (AWS `eu-central-1`), поэтому каждый запрос к базе идёт около 1–2 мс вместо около 10. Справа в **Summary** проверить: **Type**, **Plan**, **Location**, **Availability: Available**, **Total Cost**.
4. **Configure →**. Вторая страница:
   - **Image Selection and Configuration** → **Operating System** → **Ubuntu** → **24.04 LTS x64**.
   - **Server Settings**:
     - **SSH Keys** → **Add SSH Key** → вставить содержимое `~/.ssh/id_ed25519.pub` (имя, например, `pasha-mac`) → отметить его;
     - **Firewall Group** → `implace-web` (из 1.1);
     - **IP Address** и **Startup Script** не трогать.
   - **Server 1 Hostname:** `implace`; **Server 1 Label:** `implace-demo`.
   - **Additional Features**:
     - **Instance Connectivity:** «Instance(s) with Public IP», Public IPv4 включён. IPv6 — по желанию (тогда AAAA-запись в шаге 2 и IPv6-правила в 1.1).
     - **Automatic Backups:** включены по умолчанию (+20% к цене). Для демо можно выключить: снять галочку → «Yes, I understand the risks.» → **Disable Automatic Backups**. Код в git, база в Neon, на сервере нечего терять.
     - **VPC Network**, **DDoS Protection**, **Cloud-Init User Data** — не нужны.
     - **Limited User Login** — не включать: гайд ниже работает от `root`, а затем от своего пользователя `deploy`. Если включишь, Vultr создаст `linuxuser` с sudo, и все команды шага 3 нужно выполнять через `sudo`.
5. **Deploy**. Через 1–2 минуты статус сервера **Running**. На странице сервера (**Overview**) есть **IP Address** — дальше это `<IP>`. Там же **Username** и **Password**: нужны, только если ключ не сработал (вход через **View Console**).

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

# На образах Ubuntu от Vultr ufw уже включён и пропускает только SSH: порты 80/443 открываем ниже,
# иначе Caddy не получит сертификат.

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
- `ELEVENLABS_API_KEY` — для голосового ввода (без него работает распознавание браузера);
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

Одна команда с Mac (SSH через Tailscale, запись `implace` в `~/.ssh/config`):

```bash
ssh implace /opt/implace/deploy/update.sh
```

Что делает [deploy/update.sh](../deploy/update.sh):
- `git pull` ветки `main`;
- сборка;
- пересоздание **всех** контейнеров, включая Caddy;
- удаление старых образов;
- проверка `/api/health` и коммита, который реально отдаёт сайт (заголовок `X-Implace-Commit`).

Если коммит не совпал, скрипт завершится с ошибкой.

**Кэш.**
- Next.js помечает страницу как кэшируемую на год, поэтому старая страница грузила старые скрипты. Теперь Caddy отдаёт страницы с `Cache-Control: no-cache, must-revalidate`: браузер при каждой загрузке сверяется с сервером, и новая версия видна при обычной перезагрузке, без Cmd+Shift+R. Это работает и с иконкой на iPad.
- Скрипты в `/_next/static/` кэшируются навсегда, потому что их имена меняются при каждой сборке.
- Проверка, какой коммит живой: `curl -sI https://implace.xyz | grep -i x-implace-commit`.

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
