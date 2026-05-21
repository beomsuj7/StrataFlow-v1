"""
AI/LLM Monitoring and Observability

Provides structured logging, metrics collection, and alerting for AI/LLM features.
Integrates with Prometheus for metrics and supports custom alert rules.
"""

import time
from typing import Optional, Dict, Any, Callable
from functools import wraps
from datetime import datetime
from dataclasses import dataclass, asdict
from enum import Enum

from shared.core.logger import get_logger

logger = get_logger(__name__)


class MetricType(str, Enum):
    """Types of AI/LLM metrics"""
    LATENCY = "latency"
    TOKEN_COUNT = "token_count"
    COST = "cost"
    CACHE_HIT = "cache_hit"
    CACHE_MISS = "cache_miss"
    ERROR = "error"
    API_CALL = "api_call"


@dataclass
class LLMMetrics:
    """Metrics for LLM API calls"""
    model: str
    operation: str  # e.g., "market_insight", "sentiment_analysis"
    latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    cache_hit: bool = False
    success: bool = True
    error_type: Optional[str] = None
    timestamp: Optional[datetime] = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()
        if self.total_tokens == 0:
            self.total_tokens = self.input_tokens + self.output_tokens
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging"""
        data = asdict(self)
        data['timestamp'] = self.timestamp.isoformat()
        return data
    
    def to_prometheus_labels(self) -> Dict[str, str]:
        """Convert to Prometheus label format"""
        return {
            "model": self.model,
            "operation": self.operation,
            "cache_hit": str(self.cache_hit).lower(),
            "success": str(self.success).lower(),
            "error_type": self.error_type or "none"
        }


class AIMonitor:
    """
    Monitoring and observability for AI/LLM features
    
    Features:
    - Structured logging for all LLM operations
    - Prometheus metrics export
    - Cost tracking and alerting
    - Performance monitoring (latency, throughput)
    - Error tracking and categorization
    
    Usage:
        monitor = AIMonitor()
        
        # Decorator usage
        @monitor.track_llm_call(operation="market_insight")
        async def generate_insight(prompt: str) -> str:
            return await llm.generate(prompt)
        
        # Manual tracking
        with monitor.track_operation("sentiment_analysis", model="gpt-4"):
            result = await analyze_sentiment(text)
    """
    
    def __init__(self):
        self._metrics_buffer = []
        self._total_cost = 0.0
        self._total_calls = 0
        self._total_errors = 0
        
        logger.info("AI Monitor initialized")
    
    def track_llm_call(
        self,
        operation: str,
        track_cost: bool = True,
        alert_on_error: bool = True
    ):
        """
        Decorator to track LLM API calls with comprehensive metrics.
        
        Args:
            operation: Operation name (e.g., "market_insight", "stock_recommendation")
            track_cost: Enable cost tracking
            alert_on_error: Send alert on error
        
        Usage:
            @monitor.track_llm_call(operation="news_analysis")
            async def analyze_news(prompt: str, model: str = "gpt-4") -> str:
                return await llm.generate(prompt)
        """
        def decorator(func: Callable):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                start_time = time.time()
                model = kwargs.get('model', 'unknown')
                
                # Extract operation context
                operation_context = {
                    "operation": operation,
                    "model": model,
                    "function": func.__name__,
                    "start_time": datetime.now().isoformat()
                }
                
                logger.info(
                    f"Starting LLM operation: {operation}",
                    **operation_context
                )
                
                try:
                    # Execute function
                    result = await func(*args, **kwargs)
                    
                    # Calculate metrics
                    latency_ms = (time.time() - start_time) * 1000
                    
                    # Extract token counts and cost from result if available
                    tokens_in = getattr(result, 'input_tokens', 0) if hasattr(result, 'input_tokens') else kwargs.get('estimated_input_tokens', 0)
                    tokens_out = getattr(result, 'output_tokens', 0) if hasattr(result, 'output_tokens') else kwargs.get('estimated_output_tokens', 0)
                    
                    cost = 0.0
                    if track_cost:
                        cost = self._estimate_cost(model, tokens_in + tokens_out)
                    
                    # Create metrics
                    metrics = LLMMetrics(
                        model=model,
                        operation=operation,
                        latency_ms=latency_ms,
                        input_tokens=tokens_in,
                        output_tokens=tokens_out,
                        estimated_cost_usd=cost,
                        cache_hit=kwargs.get('from_cache', False),
                        success=True
                    )
                    
                    # Log success
                    self._log_metrics(metrics)
                    
                    # Update counters
                    self._total_calls += 1
                    self._total_cost += cost
                    
                    logger.info(
                        f"LLM operation completed: {operation}",
                        latency_ms=round(latency_ms, 2),
                        tokens=tokens_in + tokens_out,
                        cost_usd=round(cost, 6),
                        **operation_context
                    )
                    
                    return result
                    
                except Exception as e:
                    # Calculate metrics for error case
                    latency_ms = (time.time() - start_time) * 1000
                    
                    metrics = LLMMetrics(
                        model=model,
                        operation=operation,
                        latency_ms=latency_ms,
                        success=False,
                        error_type=type(e).__name__
                    )
                    
                    # Log error
                    self._log_metrics(metrics)
                    self._total_errors += 1
                    
                    logger.error(
                        f"LLM operation failed: {operation}",
                        error=str(e),
                        error_type=type(e).__name__,
                        latency_ms=round(latency_ms, 2),
                        **operation_context,
                        exc_info=True
                    )
                    
                    # Alert on error if enabled
                    if alert_on_error:
                        self._send_alert(
                            level="error",
                            message=f"LLM operation failed: {operation}",
                            context={
                                **operation_context,
                                "error": str(e),
                                "error_type": type(e).__name__
                            }
                        )
                    
                    raise
            
            return wrapper
        return decorator
    
    def _log_metrics(self, metrics: LLMMetrics) -> None:
        """Log metrics with structured format"""
        # Structured logging
        logger.info(
            "llm_metrics",
            **metrics.to_dict()
        )
        
        # Buffer for batch processing
        self._metrics_buffer.append(metrics)
        
        # Flush buffer if it gets too large
        if len(self._metrics_buffer) > 100:
            self._flush_metrics()
    
    def _flush_metrics(self) -> None:
        """
        Flush metrics buffer (batch export to monitoring system)
        
        NOTE: Prometheus export implementation.
        Metrics are already recorded via prometheus_client library in prometheus_metrics.py.
        This buffer is for additional logging/debugging purposes.
        
        For Prometheus integration:
        1. Metrics are auto-collected by prometheus_client (already implemented)
        2. Expose /metrics endpoint in FastAPI (already done in backend/main.py)
        3. Configure Prometheus server to scrape http://backend:28001/metrics
        4. Add Grafana dashboard for visualization
        
        See backend/app/infrastructure/monitoring/prometheus_metrics.py for metric definitions.
        """
        if not self._metrics_buffer:
            return
        
        logger.debug(
            f"Flushing {len(self._metrics_buffer)} metrics to monitoring system",
            metrics_count=len(self._metrics_buffer)
        )
        
        # Metrics are already exported via Prometheus client library
        # This buffer is for additional debugging/logging only
        self._metrics_buffer.clear()
    
    def _estimate_cost(self, model: str, tokens: int) -> float:
        """Estimate cost based on model and token count"""
        # Cost per 1K tokens (approximate - update with actual pricing)
        cost_per_1k = {
            "gpt-4": 0.03,
            "gpt-3.5-turbo": 0.002,
            "claude-3-opus": 0.015,
            "claude-3-sonnet": 0.003,
            "claude-3-haiku": 0.00025,
        }
        
        for key, cost in cost_per_1k.items():
            if key in model.lower():
                return (tokens / 1000) * cost
        
        # Default fallback
        return (tokens / 1000) * 0.01
    
    def _send_alert(self, level: str, message: str, context: Dict[str, Any]) -> None:
        """Send alert to monitoring system"""
        alert_data = {
            "level": level,
            "message": message,
            "timestamp": datetime.now().isoformat(),
            "service": "ai_service",
            **context
        }
        
        # Log alert
        if level == "error":
            logger.error(f"ALERT: {message}", **alert_data)
        elif level == "warning":
            logger.warning(f"ALERT: {message}", **alert_data)
        else:
            logger.info(f"ALERT: {message}", **alert_data)
        
        # INTEGRATION GUIDE: External Alerting System
        # This method provides a hook for integrating with external alerting systems.
        # The alert_data dict contains all necessary information for external systems.
        #
        # Implementation examples:
        #
        # 1. Slack Integration:
        #    import requests
        #    slack_webhook = os.getenv('SLACK_WEBHOOK_URL')
        #    if slack_webhook:
        #        requests.post(slack_webhook, json={"text": f"{level.upper()}: {message}"})
        #
        # 2. PagerDuty Integration:
        #    from pypd import Event
        #    if level == "error":
        #        Event.create(data={
        #            'routing_key': os.getenv('PAGERDUTY_KEY'),
        #            'event_action': 'trigger',
        #            'payload': {'summary': message, 'severity': level}
        #        })
        #
        # 3. Email Notification:
        #    if level in ["error", "warning"]:
        #        send_email(to=os.getenv('ALERT_EMAIL'), subject=f"AI Monitor Alert", body=message)
        #
        # 4. Custom Webhook:
        #    alert_endpoint = os.getenv('ALERT_WEBHOOK_URL')
        #    if alert_endpoint:
        #        requests.post(alert_endpoint, json=alert_data, timeout=5)
        #
        # For production deployment, uncomment and configure one of the above methods
        # or implement your organization's alerting mechanism here.
    
    def get_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics"""
        return {
            "total_calls": self._total_calls,
            "total_errors": self._total_errors,
            "error_rate": (self._total_errors / self._total_calls * 100) if self._total_calls > 0 else 0,
            "total_cost_usd": round(self._total_cost, 4),
            "avg_cost_per_call": round(self._total_cost / self._total_calls, 6) if self._total_calls > 0 else 0
        }
    
    def reset_stats(self) -> None:
        """Reset statistics"""
        self._total_cost = 0.0
        self._total_calls = 0
        self._total_errors = 0
        self._metrics_buffer.clear()
        logger.info("AI Monitor statistics reset")


# Global monitor instance
_ai_monitor: Optional[AIMonitor] = None


def get_ai_monitor() -> AIMonitor:
    """Get or create global AI monitor instance"""
    global _ai_monitor
    if _ai_monitor is None:
        _ai_monitor = AIMonitor()
    return _ai_monitor
