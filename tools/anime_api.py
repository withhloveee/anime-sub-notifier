import aiohttp
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import quote
from db.models import Subscription

ANILIST_URL = "https://graphql.anilist.co"
IST = ZoneInfo("Asia/Kolkata")

# GraphQL Request Function
async def anilist_request(query, variables=None):

    async with aiohttp.ClientSession() as session:
        async with session.post(
            ANILIST_URL,
            json={
                "query": query,
                "variables": variables or {}
            }
        ) as response:

            if response.status != 200:
                return None

            data = await response.json()

            if "errors" in data:
                return None

            return data.get("data")

async def getAnimeName(anime_id):

    query = """
    query ($id: Int) {
        Media(id: $id, type: ANIME) {
            title {
                english
                romaji
            }
        }
    }
    """

    data = await anilist_request(query, {"id": anime_id})

    if not data or not data.get("Media"):
        return None

    title = data["Media"]["title"]

    return title.get("english") or title.get("romaji")

async def getLastNotifiedEp(anime_id):

    query = """
    query ($id: Int) {
        Media(id: $id, type: ANIME) {
            airingSchedule(
                notYetAired: false,
                page: 1,
                perPage: 50
            ) {
                nodes {
                    episode
                    airingAt
                }
            }
        }
    }
    """

    data = await anilist_request(query, {"id": anime_id})

    if not data or not data.get("Media"):
        return None

    schedule = data["Media"]["airingSchedule"]["nodes"]

    if not schedule:
        return None

    now = datetime.now(timezone.utc).timestamp()

    aired = [
        ep for ep in schedule
        if ep["airingAt"] <= now
    ]

    if not aired:
        return None

    aired.sort(key=lambda ep: ep["airingAt"])

    return aired[-1]["episode"]

async def getNextEpisode(anime_id):

    query = """
    query ($id: Int) {
        Media(id: $id, type: ANIME) {
            nextAiringEpisode {
                episode
                airingAt
            }
        }
    }
    """

    data = await anilist_request(query, {"id": anime_id})

    if not data or not data.get("Media"):
        return None

    next_ep = data["Media"].get("nextAiringEpisode")

    if not next_ep:
        return None

    release_time = datetime.fromtimestamp(
        next_ep["airingAt"],
        tz=IST
    )

    return release_time.strftime("%d %B %Y at %I:%M %p")

async def getAnimeCoverImage(anime_id):

    query = """
    query ($id: Int) {
        Media(id: $id, type: ANIME) {
            coverImage {
                large
            }
        }
    }
    """

    data = await anilist_request(query, {"id": anime_id})

    if not data or not data.get("Media"):
        return None

    return data["Media"]["coverImage"]["large"]

async def search_anime(query):

    graphql_query = """
    query ($search: String) {
        Page(page: 1, perPage: 10) {
            media(
                search: $search,
                type: ANIME,
                sort: SEARCH_MATCH
            ) {
                id
                title {
                    english
                    romaji
                }
            }
        }
    }
    """

    data = await anilist_request(
        graphql_query,
        {"search": query}
    )

    if not data:
        return None

    results = data["Page"]["media"]

    if not results:
        return None

    output = ""

    for match in results:

        title = match["title"]

        anime_name = title.get("english") or title.get("romaji")

        output += f"{anime_name}\n"
        output += f"id: {match['id']}\n\n"

    return output

async def check_finished_airing(anime_id):

    query = """
    query ($id: Int) {
        Media(id: $id, type: ANIME) {
            status
        }
    }
    """

    data = await anilist_request(query, {"id": anime_id})

    if not data or not data.get("Media"):
        return None

    return data["Media"]["status"] == "FINISHED"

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

    subscription_found = Subscription.get_or_none(
        user_id=user_id,
        anime_id=anime_id
    )

    if subscription_found:
        return "You're already subscribed to this anime! 📺"

    Subscription.create(
        user_id=user_id,
        anime_name=anime_name,
        anime_id=anime_id,
        last_notified_ep=last_notified_ep
    )

    return f""""{anime_name}" has been added to your notifications! ✅

📺 Last episode released: {last_notified_ep}"""

async def getAiringAnime(day_offset: int):

    if day_offset < 0 or day_offset > 2:
        return "I can only check today and the next 2 days."

    target_date = datetime.now(IST).date() + timedelta(
        days=day_offset
    )

    start_time = datetime.combine(
        target_date,
        datetime.min.time(),
        tzinfo=IST
    )

    end_time = start_time + timedelta(days=1)

    start_timestamp = int(start_time.timestamp())
    end_timestamp = int(end_time.timestamp())

    query = """
    query ($page: Int, $start: Int, $end: Int) {
        Page(page: $page, perPage: 50) {
            pageInfo {
                hasNextPage
            }
            airingSchedules(
                airingAt_greater: $start,
                airingAt_lesser: $end
            ) {
                episode
                airingAt
                media {
                    title {
                        english
                        romaji
                    }
                }
            }
        }
    }
    """

    results = []
    page = 1

    while True:

        data = await anilist_request(
            query,
            {
                "page": page,
                "start": start_timestamp - 1,
                "end": end_timestamp
            }
        )

        if not data:
            return "Failed to fetch the airing schedule."

        page_data = data["Page"]

        for anime in page_data["airingSchedules"]:

            airing_time = datetime.fromtimestamp(
                anime["airingAt"],
                tz=IST
            )

            if airing_time.date() != target_date:
                continue

            title = anime["media"]["title"]

            anime_name = title.get("english") or title.get("romaji")

            results.append(
                f"{anime_name} | "
                f"Episode: {anime['episode']} | "
                f"At: {airing_time.strftime('%d %B, %I:%M %p')}"
            )

        if not page_data["pageInfo"]["hasNextPage"]:
            break

        page += 1

    if not results:
        return f"No anime found airing on {target_date.strftime('%d %B %Y')}."

    return (
        f"Anime airing on {target_date.strftime('%d %B %Y')} (IST):\n\n"
        + "\n\n".join(results)
    )

async def getNextEpisodeDetails(anime_id):

    query = """
    query ($id: Int) {
        Media(id: $id, type: ANIME) {
            nextAiringEpisode {
                episode
                airingAt
            }
        }
    }
    """

    data = await anilist_request(query, {"id": anime_id})

    if not data or not data.get("Media"):
        return None

    next_ep = data["Media"].get("nextAiringEpisode")

    if not next_ep:
        return None

    release_time = datetime.fromtimestamp(
        next_ep["airingAt"],
        tz=IST
    )

    return {
        "episode": next_ep["episode"],
        "release_time": release_time.strftime(
            "%d %B %Y at %I:%M %p"
        )
    }

async def getAnimeDetails(anime_id):

    query = """
    query ($id: Int) {
        Media(id: $id, type: ANIME) {
            id
            title {
                english
                romaji
            }
            description
            genres
            episodes
            status
            format
            averageScore
            coverImage {
                large
            }
            siteUrl
        }
    }
    """

    data = await anilist_request(query, {"id": anime_id})

    if not data or not data.get("Media"):
        return {"error": "Could not fetch anime details from AniList."}

    anime = data["Media"]
    title = anime.get("title") or {}

    return {
        "id": anime["id"],
        "title": title.get("english") or title.get("romaji"),
        "description": anime.get("description"),
        "genres": anime.get("genres", []),
        "episodes": anime.get("episodes"),
        "status": anime.get("status"),
        "format": anime.get("format"),
        "average_score": anime.get("averageScore"),
        "cover_image": anime.get("coverImage", {}).get("large"),
        "site_url": anime.get("siteUrl")
    }