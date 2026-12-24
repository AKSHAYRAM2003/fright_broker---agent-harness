from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class Limits:
    steps_per_wake: int = 12
    tokens_per_load: int = 200_000
    tokens_per_day: int = 2_000_000  # for one broker, midnight to midnight in India. Counts for free models too
    dollars_per_day: float = 5.0  # as reported by the provider
    context_tokens: int = 16_000  # history sent to the model per call; older turns become a short record
    unanswered_messages: int = 2  # follow-ups in a row to one person without a reply
    transporters_per_load: int = 8
    pending_timers: int = 5
    price_wait_minutes: int = 30  # how long other transporters get to give a price before a booking is proposed
    check_after_minutes: int = 30  # an open load left with nothing planned is looked at again after this
    vehicle_details_minutes: int = 120  # a booked transporter gets this long to send vehicle, driver and papers
    details_before_pickup_hours: int = 12  # once they have answered, they are asked again only this close to loading
    loading_grace_minutes: int = 120  # after the pickup time, before the app asks whether the truck is loaded
    trip_update_hours: int = 12  # without news, while loaded or travelling, or when the pickup time is not known
    answer_wait_minutes: int = 120  # after asking, before the broker is told there is no answer
    delivery_by: time = time(20, 0)  # on the expected delivery day
    quiet_from: time = time(21, 0)
    quiet_until: time = time(8, 0)

    def send_time(self, now: datetime) -> datetime:
        """Now, or 8am IST if the agent wants to write at night."""
        local = now.astimezone(IST)
        if self.quiet_until <= local.time() < self.quiet_from:
            return now
        day = local.date() + timedelta(days=1 if local.time() >= self.quiet_from else 0)
        return datetime.combine(day, self.quiet_until, IST).astimezone(timezone.utc)
