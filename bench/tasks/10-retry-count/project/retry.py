def retry(action, attempts: int, on_error=None):
    """Call action up to `attempts` times. Raise the last error if all of them fail."""
    last = None
    for number in range(1, attempts):
        try:
            return action()
        except Exception as error:
            last = error
            if on_error:
                on_error(number, error)
    raise last
