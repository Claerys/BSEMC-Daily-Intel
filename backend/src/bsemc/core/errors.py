"""Error hierarchy. Workers retry RetryableError with backoff; PermanentError fails the job at once."""


class BsemcError(Exception):
    """Base for errors raised by our code."""


class RetryableError(BsemcError):
    """Transient: network timeouts, HTTP 5xx, rate limits, lock contention."""


class PermanentError(BsemcError):
    """Will fail the same way on retry: bad input, parse failure, a source that forbids access."""


class NotFoundError(PermanentError):
    pass
