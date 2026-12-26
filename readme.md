# anime-sub-notifier

A small Telegram bot that pings you when a new subtitled episode of an anime you follow comes out. I got tired of checking release dates by hand, so I made this.

There are no commands to learn. Just talk to it.

## How to use it

Send `/start` to the bot, then type whatever you want:

- `subscribe me to frieren s3`
- `what's airing today?`
- `anything airing tomorrow?`
- or just send an anime name and it'll look it up

If more than one anime matches, it shows you the options and asks which one you meant. Once you pick, you're subscribed, and it messages you when a new SUB episode drops.

## How it works

- An AI model (through [OpenRouter](https://openrouter.ai/)) reads your message and decides what to do, like searching, subscribing, or checking the schedule.
- All anime data, including search results, episode details, and SUB release schedules, comes from the [AnimeSchedule API](https://animeschedule.net/api/v3/documentation/anime).
- A background job checks for new SUB episodes every 30 minutes and sends notifications.
- Your subscriptions are saved in a database so they survive restarts.

## Setup

You'll need Python 3.10+, a Telegram bot token (get one from [@BotFather](https://t.me/BotFather)), and an [OpenRouter](https://openrouter.ai/) API key.

```bash
git clone https://github.com/withhloveee/anime-sub-notifier.git
cd anime-sub-notifier
pip install -r requirements.txt
```

Make a `.env` file in the project folder:

```env
TELEGRAM_API_TOKEN=your_telegram_bot_token
OPENROUTER_API_KEY=your_openrouter_key
ANIMESCHEDULE_API_TOKEN=your_animeschedule_api_token
DB_URL=your_database_url
```

Uses Peewee ORM, so PostgreSQL, MySQL, or SQLite can be used. I use PostgreSQL.

Then run it:

```bash
python main.py
```

## How it's laid out

```text
main.py
handlers/
    messages.py
    start.py
jobs/
    timer.py
db/
    models.py
tools/
    anime_api.py
    anime_db.py
ai/
    system_prompt.txt
    tool_definitions.json
```

- `main.py` starts the bot and sets up the 30-minute timer.
- `handlers/` handles `/start` and message handling.
- `jobs/` contains the repeating episode check.
- `db/` handles saving what each user follows.
- `tools/` contains AnimeSchedule API requests and database functions the AI can call.
- `ai/` contains the AI prompt and tool definitions.

## Notes

- It uses long polling.
- The episode check runs every 1800 seconds. You can change `interval` in `main.py`.
- Only SUB release schedules are used for episode notifications, not Japanese RAW broadcast schedules.