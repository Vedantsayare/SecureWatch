"""SecureWatch sensor for Python web applications."""

from securewatch_sensor.client import SecureWatchClient
from securewatch_sensor.middleware import SecureWatchMiddleware

__all__ = ["SecureWatchClient", "SecureWatchMiddleware"]
