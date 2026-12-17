from db.models import User,Subscription

def get_user_subscriptions(user_id):

    subscriptions = Subscription.select(
        Subscription.anime_id,
        Subscription.anime_name
    ).where(
        Subscription.user_id == user_id
    )

    return [
        {
            "anime_id": sub.anime_id,
            "anime_name": sub.anime_name
        }
        for sub in subscriptions
    ]

def is_subscribed(user_id, anime_id):

    return Subscription.select().where(
        (Subscription.user_id == user_id) &
        (Subscription.anime_id == anime_id)
    ).exists()