from db.models import db, Subscription, User
from tools.anime_api import (
    getLastNotifiedEp,
    getAnimeCoverImage,
    getNextEpisode
)

async def timer(context):
    print("Timer was called...")

    # Cache episode numbers for this timer execution
    episode_cache = {}

    with db.connection_context():
        users = User.select()

        for user in users:
            user_id = user.user_id

            for subscription in user.subscriptions:
                anime_id = subscription.anime_id
                anime_name = subscription.anime_name

                # Get latest episode (from cache or API)
                if anime_id not in episode_cache:
                    episode_cache[anime_id] = await getLastNotifiedEp(anime_id)

                latest_episode = episode_cache[anime_id]
                last_notified = subscription.last_notified_ep

                # Skip if no new episode is available
                if latest_episode is None or latest_episode == last_notified:
                    continue

                # Prepare notification
                next_episode_time = await getNextEpisode(anime_id)

                caption = (
                    f"📺 {anime_name}\n\n"
                    f"🎉 Episode {latest_episode} just dropped."
                )

                if next_episode_time:
                    caption += f"\n\n📅 Next episode:\n{next_episode_time} IST"

                # Send notification
                cover_image = await getAnimeCoverImage(anime_id)

                await context.bot.send_photo(
                    chat_id=user_id,
                    photo=cover_image,
                    caption=caption
                )

                # Update database
                subscription.last_notified_ep = latest_episode
                subscription.save()

    del episode_cache