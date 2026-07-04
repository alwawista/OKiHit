from arq.cron import cron

from app.worker.queue import redis_settings
from app.config import get_settings
from app.worker.tasks import (
    generate_song_job,
    release_referral_rewards_job,
    scan_ok_friend_birthdays_job,
)


class WorkerSettings:
    redis_settings = redis_settings()
    functions = [generate_song_job, release_referral_rewards_job, scan_ok_friend_birthdays_job]
    cron_jobs = [
        cron(release_referral_rewards_job, hour=0, minute=5),
        cron(scan_ok_friend_birthdays_job, hour=get_settings().ok_birthday_scan_hour, minute=0),
    ]
    max_jobs = 4
    job_timeout = 1800
    max_tries = 3
