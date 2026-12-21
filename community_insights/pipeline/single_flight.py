"""One check at a time: requests that come together wait for the same check."""

import time
from collections.abc import Callable

from django.core.cache import caches

POLL = 0.05  # seconds between looking whether the check is done
LONGEST = 10  # seconds a check may take; then the lock is free again


class SingleFlight:
    """Runs a check once for all the requests that ask for it at the same time.

    The first request takes a lock in the cache that all processes share (``bots``: Redis when
    there is one) and runs the check; the others wait until it is done and get its result.
    The check only reads and writes the database, such as queueing a fetch, so the wait is
    short. Without the lock after ``LONGEST`` seconds, a waiting request answers False.

    Args:
        cache: The name of the cache of the lock.
        sleep: Waits so many seconds; tests give one that waits not.
        clock: Seconds that count up; tests give their own.
    """

    def __init__(
        self,
        cache: str = "bots",
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Lock in a cache.

        Args:
            cache: The name of the cache of the lock.
            sleep: Waits so many seconds.
            clock: Seconds that count up.
        """
        self.cache = caches[cache]
        self.sleep = sleep
        self.clock = clock

    def run(self, key: str, check: Callable[[], bool]) -> bool:
        """Run the check, or wait for the one that runs.

        Args:
            key: What is checked, the same for the requests that share the check.
            check: The check; True if it did something, such as queueing a fetch.

        Returns:
            What the check returned, here or in the request that ran it.
        """
        lock, done = f"single-flight:{key}", f"single-flight:{key}:done"
        if self.cache.add(lock, 1, LONGEST):
            try:
                result = bool(check())
                self.cache.set(done, result, LONGEST)
                return result
            finally:
                self.cache.delete(lock)
        end = self.clock() + LONGEST
        while self.cache.get(lock) is not None and self.clock() < end:
            self.sleep(POLL)
        return bool(self.cache.get(done, False))
