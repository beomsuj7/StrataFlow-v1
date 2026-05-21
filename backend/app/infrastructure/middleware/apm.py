"""
Elastic APM Middleware for FastAPI
Provides distributed tracing, error capturing, and performance monitoring.
Sends data to Elasticsearch APM server for Kibana APM visualization.
"""

import os
from typing import Optional
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from shared.core.logger import get_logger

logger = get_logger(__name__)

# APM Client singleton
_apm_client = None


def get_apm_client():
    """Get or create the APM client singleton."""
    global _apm_client
    if _apm_client is not None:
        return _apm_client

    apm_enabled = os.getenv("ELASTIC_APM_ENABLED", "false").lower() == "true"
    if not apm_enabled:
        return None

    try:
        import elasticapm
        _apm_client = elasticapm.Client(
            service_name=os.getenv("ELASTIC_APM_SERVICE_NAME", "kis-backend"),
            server_url=os.getenv("ELASTIC_APM_SERVER_URL", "http://localhost:8200"),
            environment=os.getenv("ENVIRONMENT", "development"),
            secret_token=os.getenv("ELASTIC_APM_SECRET_TOKEN", ""),
            capture_body="errors",
            transaction_sample_rate=float(os.getenv("ELASTIC_APM_SAMPLE_RATE", "0.5")),
            span_stack_trace_min_duration="5ms",
            use_elastic_traceparent_header=True,
        )
        logger.info("Elastic APM client initialized", service_name=_apm_client.config.service_name)
        return _apm_client
    except ImportError:
        logger.warning("elastic-apm package not installed, APM disabled")
        return None
    except Exception as e:
        logger.error("Failed to initialize APM client", error=str(e))
        return None


class ElasticAPMMiddleware(BaseHTTPMiddleware):
    """
    Starlette middleware that creates APM transactions for each request.
    Captures:
    - Transaction name (method + path)
    - HTTP status code
    - Request/response headers (filtered)
    - Error details on 5xx
    - trace_id correlation with structured logs
    """

    def __init__(self, app):
        super().__init__(app)
        self.client = get_apm_client()

    async def dispatch(self, request: Request, call_next) -> Response:
        if not self.client:
            return await call_next(request)

        import elasticapm

        # Begin transaction
        elasticapm.instrument()
        self.client.begin_transaction("request")

        # Set transaction context
        trace_id = None
        try:
            response = await call_next(request)

            # Set result based on status
            result = f"HTTP {response.status_code}"
            if response.status_code < 400:
                outcome = "success"
            elif response.status_code < 500:
                outcome = "failure"
            else:
                outcome = "failure"

            # Get trace_id for log correlation
            transaction = elasticapm.get_transaction()
            if transaction:
                trace_id = transaction.trace_parent.trace_id if transaction.trace_parent else None

            self.client.end_transaction(
                name=f"{request.method} {request.url.path}",
                result=result,
            )

            # Inject trace_id into response headers for frontend correlation
            if trace_id:
                response.headers["X-Trace-Id"] = trace_id

            return response

        except Exception as exc:
            self.client.capture_exception()
            self.client.end_transaction(
                name=f"{request.method} {request.url.path}",
                result="HTTP 500",
            )
            raise


def capture_error(exception: Exception, extra: Optional[dict] = None):
    """Manually capture an exception to APM."""
    client = get_apm_client()
    if client:
        import elasticapm
        elasticapm.label(**(extra or {}))
        client.capture_exception()


def get_trace_id() -> Optional[str]:
    """Get current trace_id for log correlation."""
    try:
        import elasticapm
        transaction = elasticapm.get_transaction()
        if transaction and transaction.trace_parent:
            return transaction.trace_parent.trace_id
    except (ImportError, AttributeError):
        pass
    return None
