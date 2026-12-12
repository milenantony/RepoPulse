def is_rate_limited(error):
    if isinstance(error, BaseExceptionGroup):
        return any(is_rate_limited(item) for item in error.exceptions)
    response = getattr(error, "response", None)
    status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    headers = getattr(response, "headers", {})
    if status == 429 or (status == 403 and (
        headers.get("X-RateLimit-Remaining") == "0" or headers.get("Retry-After")
    )):
        return True
    message = str(error).casefold()
    return any(marker in message for marker in (
        "rate limit exceeded", "rate limit reached", "resource_exhausted", "too many requests",
    ))
