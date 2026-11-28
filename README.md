# Sperrmüll Bonn — Telegram Mini App

Список улиц Бонна, где в выбранный день выставляют Sperrmüll (без карты и маршрутов), плюс публикация в канал из админ-панели.

**Данные:** открытый CSV bonnorange (`data/sources.json`). Playwright и сайт www5.bonn.de больше не нужны: `python -m sperrmuell_bonn.build_schedule` скачивает CSV и собирает `web/data/schedule.json` за несколько секунд.
**Правило D-1:** вывоз в день P → выставить в P−1. В приложении и в посте дата = день выставления.
Файл на 2027 год подхватится сам (опциональный источник в `data/sources.json`), как только bonnorange его опубликует. Workflow запускается по понедельникам и вручную.

## Установка
1. Новый репозиторий `bonn-sperrmuell`, залейте содержимое. Settings → Pages → Source: **GitHub Actions**. Settings → Actions → Workflow permissions: **Read and write**.
2. Запустите Actions → **Update schedule** (или оставьте готовый `web/data/schedule.json`).
3. Новый бот у @BotFather и новый канал (бот — админ канала). В BotFather: Menu Button / Web App → `https://<user>.github.io/bonn-sperrmuell/`.
4. `worker/wrangler.toml`: замените `<user>`, создайте KV (`npx wrangler kv namespace create STATE`) и раскомментируйте блок KV.
5. Секреты (в папке `worker`): `npx wrangler secret put` для `BOT_TOKEN`, `CHANNEL_ID`, `ADMIN_IDS` (ваш Telegram ID, через запятую), `ADMIN_CHAT_ID` (ваш ID, для «Тест себе»), `GH_TOKEN` (fine-grained токен репозитория: Actions — Read and write). Затем `npx wrangler deploy`.
6. Адрес Worker впишите в `web/config.js` (`API_URL`).

Ссылки «map» в постах: `POST_MAP_LINKS = "false"` в `wrangler.toml` отключает их.
Диагностика админ-панели: 5 нажатий на заголовок в приложении.

## Тесты
`pip install -r requirements.txt pytest && python -m pytest -q` и `npm test`.
