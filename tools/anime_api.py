import aiohttp
import os
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from db.models import Subscription

ANIMESCHEDULE_URL = "https://animeschedule.net/api/v3"
IMAGE_URL = "https://img.animeschedule.net/production/assets/public/img/"
API_TOKEN = os.getenv("ANIMESCHEDULE_API_TOKEN")
IST = ZoneInfo("Asia/Kolkata")


async def animeschedule_request(endpoint, params=None):
    headers = {"Authorization": f"Bearer {API_TOKEN}"}

    async with aiohttp.ClientSession() as session:
        async with session.get(f"{ANIMESCHEDULE_URL}{endpoint}", params=params or {}, headers=headers) as response:
            if response.status != 200:
                return None

            return await response.json()


def parse_datetime(value):
    if not value or value.startswith("0001-01-01"):
        return None

    return datetime.fromisoformat(value.replace("Z", "+00:00"))


async def get_anime(anime_id):
    return await animeschedule_request(f"/anime/{anime_id}")


async def getAnimeName(anime_id):
    anime = await get_anime(anime_id)

    if not anime:
        return None

    return anime.get("title") or anime.get("names", {}).get("english") or anime.get("names", {}).get("romaji")


async def getAnimeCoverImage(anime_id):
    anime = await get_anime(anime_id)

    if not anime or not anime.get("imageVersionRoute"):
        return None

    return IMAGE_URL + anime["imageVersionRoute"]


async def search_anime(query):
    data = await animeschedule_request("/anime", {"q": query})

    if not data or not data.get("anime"):
        return None

    output = ""

    for anime in data["anime"]:
        output += f"{anime['title']}\nid: {anime['route']}\n\n"

    return output


def has_sub_schedule(anime):
    if parse_datetime(anime.get("subPremier")):
        return True

    sub_time = parse_datetime(anime.get("subTime"))
    jpn_time = parse_datetime(anime.get("jpnTime"))

    if not sub_time or not jpn_time:
        return False

    return (sub_time.hour, sub_time.minute) != (jpn_time.hour, jpn_time.minute)


async def get_sub_timetable(year, week):
    return await animeschedule_request(
        "/timetables/sub",
        {"year": year, "week": week, "tz": "Asia/Kolkata"}
    )


async def get_anime_sub_episodes(anime_id, weeks_back=8, weeks_forward=2):
    anime = await get_anime(anime_id)

    if not anime:
        return None, None

    if not has_sub_schedule(anime):
        return anime, []

    now = datetime.now(IST)
    schedules = []

    for offset in range(-weeks_back, weeks_forward + 1):
        year, week, _ = (now + timedelta(weeks=offset)).isocalendar()
        timetable = await get_sub_timetable(year, week)

        if not timetable:
            continue

        for episode in timetable:
            if episode.get("route") != anime_id:
                continue

            if episode.get("airType") != "sub":
                continue

            episode_time = parse_datetime(episode.get("episodeDate"))

            if not episode_time:
                continue

            schedules.append({
                "episode": episode["episodeNumber"],
                "airingAt": episode_time.timestamp()
            })

    schedules = list({(ep["episode"], ep["airingAt"]): ep for ep in schedules}.values())
    schedules.sort(key=lambda ep: ep["airingAt"])

    return anime, schedules


async def getLastNotifiedEp(anime_id):
    anime, schedule = await get_anime_sub_episodes(anime_id, weeks_back=8, weeks_forward=0)

    if anime is None or not schedule:
        return None

    now = datetime.now(IST).timestamp()
    aired = [ep for ep in schedule if ep["airingAt"] <= now]

    if not aired:
        return None

    return aired[-1]["episode"]


async def getNextEpisode(anime_id):
    anime, schedule = await get_anime_sub_episodes(anime_id, weeks_back=0, weeks_forward=2)

    if anime is None or not schedule:
        return None

    now = datetime.now(IST).timestamp()
    upcoming = [ep for ep in schedule if ep["airingAt"] > now]

    if not upcoming:
        return None

    release_time = datetime.fromtimestamp(upcoming[0]["airingAt"], tz=IST)
    return release_time.strftime("%d %B %Y at %I:%M %p")


async def getNextEpisodeDetails(anime_id):
    anime, schedule = await get_anime_sub_episodes(anime_id, weeks_back=0, weeks_forward=2)

    if anime is None or not schedule:
        return None

    now = datetime.now(IST).timestamp()
    upcoming = [ep for ep in schedule if ep["airingAt"] > now]

    if not upcoming:
        return None

    next_ep = upcoming[0]
    release_time = datetime.fromtimestamp(next_ep["airingAt"], tz=IST)

    return {
        "episode": next_ep["episode"],
        "release_time": release_time.strftime("%d %B %Y at %I:%M %p")
    }


async def check_finished_airing(anime_id):
    anime = await get_anime(anime_id)

    if not anime:
        return None

    return anime.get("status") == "Finished"


async def subscribe(anime_id, user_id):
    anime_name = await getAnimeName(anime_id)

    if anime_name is None:
        return "Failed to get the Anime name."

    last_notified_ep = await getLastNotifiedEp(anime_id)

    if last_notified_ep is None:
        last_notified_ep = 0

    is_finished = await check_finished_airing(anime_id)

    if is_finished:
        return "This anime has already finished airing. Nothing to notify you about. 😭"

    subscription_found = Subscription.get_or_none(user_id=user_id, anime_id=anime_id)

    if subscription_found:
        return "You're already subscribed to this anime! 📺"

    Subscription.create(user_id=user_id, anime_name=anime_name, anime_id=anime_id, last_notified_ep=last_notified_ep)

    return f""""{anime_name}" has been added to your notifications! ✅

📺 Last episode released: {last_notified_ep}"""


async def getAiringAnime(day_offset: int):
    if day_offset < 0 or day_offset > 2:
        return "I can only check today and the next 2 days."

    target_date = datetime.now(IST).date() + timedelta(days=day_offset)
    start = datetime.combine(target_date, datetime.min.time(), tzinfo=IST)
    year, week, _ = start.isocalendar()

    timetable = await get_sub_timetable(year, week)

    if timetable is None:
        return "Failed to fetch the airing schedule."

    results = []

    for anime in timetable:
        if anime.get("airType") != "sub":
            continue

        episode_time = parse_datetime(anime.get("episodeDate"))

        if not episode_time or episode_time.date() != target_date:
            continue

        details = await get_anime(anime["route"])

        if not details or not has_sub_schedule(details):
            continue

        title = anime.get("title") or anime.get("english") or anime.get("romaji")

        results.append(
            f"{title} | Episode: {anime['episodeNumber']} | "
            f"At: {episode_time.strftime('%d %B, %I:%M %p')}"
        )

    if not results:
        return f"No anime found airing on {target_date.strftime('%d %B %Y')}."

    return f"Anime airing on {target_date.strftime('%d %B %Y')} (IST):\n\n" + "\n\n".join(results)


async def getAnimeDetails(anime_id):
    anime = await get_anime(anime_id)

    if not anime:
        return {"error": "Could not fetch anime details from AnimeSchedule."}

    return {
        "id": anime["route"],
        "title": anime.get("title"),
        "description": anime.get("description"),
        "genres": [genre["name"] for genre in anime.get("genres", [])],
        "episodes": anime.get("episodes"),
        "status": anime.get("status"),
        "format": [item["name"] for item in anime.get("mediaTypes", [])],
        "average_score": anime.get("stats", {}).get("averageScore"),
        "cover_image": await getAnimeCoverImage(anime_id),
        "site_url": f"https://animeschedule.net/anime/{anime_id}"
    }