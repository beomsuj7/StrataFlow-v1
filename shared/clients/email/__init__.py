"""
Email Client -- Async SMTP Integration

Provides async email sending capabilities via aiosmtplib.
Follows the same adapter pattern as ``shared.clients.llm``.
"""

from .client import EmailClient, EmailMessage

__all__ = [
    "EmailClient",
    "EmailMessage",
]
