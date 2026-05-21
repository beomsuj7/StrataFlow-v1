"""
Prometheus Metrics Exporter for AI/LLM Features

Exposes metrics in Prometheus format for monitoring and alerting.
Integrates with Grafana for visualization.
"""

from typing import Dict, Any
from prometheus_client import Counter, Histogram, Gauge, Info
from enum import Enum

# Prometheus metrics for AI/LLM operations

# API Call Counters
llm_api_calls_total = Counter(
    'llm_api_calls_total',
    'Total number of LLM API calls',
    ['model', 'operation', 'status']  # labels
)

llm_cache_operations_total = Counter(
    'llm_cache_operations_total',
    'Total number of LLM cache operations',
    ['operation', 'result']  # operation: get/set/invalidate, result: hit/miss/success/fail
)

# Latency Histograms
llm_api_latency_seconds = Histogram(
    'llm_api_latency_seconds',
    'LLM API call latency in seconds',
    ['model', 'operation'],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0]
)

# Token Usage
llm_tokens_used_total = Counter(
    'llm_tokens_used_total',
    'Total number of tokens used',
    ['model', 'operation', 'token_type']  # token_type: input/output
)

# Cost Tracking
llm_cost_usd_total = Counter(
    'llm_cost_usd_total',
    'Total estimated cost in USD',
    ['model', 'operation']
)

# Cache Metrics
llm_cache_hit_rate = Gauge(
    'llm_cache_hit_rate',
    'LLM cache hit rate percentage',
    []
)

# Error Tracking
llm_errors_total = Counter(
    'llm_errors_total',
    'Total number of LLM errors',
    ['model', 'operation', 'error_type']
)

# Crawler Metrics
crawler_requests_total = Counter(
    'crawler_requests_total',
    'Total number of crawler HTTP requests',
    ['crawler', 'domain', 'status']  # crawler: naver/hankyung, status: success/fail/rate_limited
)

crawler_rate_limit_backoff_seconds = Histogram(
    'crawler_rate_limit_backoff_seconds',
    'Crawler rate limit backoff duration',
    ['crawler', 'domain'],
    buckets=[1, 5, 10, 30, 60, 120, 300]
)

crawler_articles_scraped_total = Counter(
    'crawler_articles_scraped_total',
    'Total number of articles successfully scraped',
    ['crawler', 'category']
)

# Circuit Breaker Metrics
circuit_breaker_state = Gauge(
    'circuit_breaker_state',
    'Circuit breaker state (0=closed, 1=open, 2=half_open)',
    ['circuit_name']
)

circuit_breaker_failures_total = Counter(
    'circuit_breaker_failures_total',
    'Total number of circuit breaker failures',
    ['circuit_name']
)

# News Repository Metrics
news_repository_query_duration_seconds = Histogram(
    'news_repository_query_duration_seconds',
    'News repository query duration in seconds',
    ['query_type'],  # query_type: find_latest/search/get_by_symbols/etc
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 5.0]
)

news_repository_articles_returned = Histogram(
    'news_repository_articles_returned',
    'Number of articles returned by query',
    ['query_type'],
    buckets=[1, 10, 50, 100, 500, 1000]
)

# Trading Engine Metrics
trading_orders_total = Counter(
    'trading_orders_total',
    'Total number of orders placed through TradingEngine',
    ['symbol', 'side', 'status']  # status: FILLED/REJECTED/PENDING
)

trading_order_latency_seconds = Histogram(
    'trading_order_latency_seconds',
    'Order placement latency in seconds',
    ['side'],
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
)

price_provider_requests_total = Counter(
    'price_provider_requests_total',
    'Total number of price provider requests',
    ['source', 'status']  # source: kis/ls/naver, status: success/fail
)

trading_lock_state = Gauge(
    'trading_lock_state',
    'Trading lock state (0=unlocked, 1=locked)',
    []
)

rate_limiter_wait_seconds = Histogram(
    'rate_limiter_wait_seconds',
    'Rate limiter wait time in seconds',
    ['limiter_name'],
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0]
)


# Example alert rules for Prometheus Alertmanager
ALERT_RULES_YAML = """
# Save this as /etc/prometheus/rules/ai_alerts.yml

groups:
  - name: ai_llm_alerts
    interval: 30s
    rules:
      # High Error Rate
      - alert: HighLLMErrorRate
        expr: |
          (
            sum(rate(llm_api_calls_total{status="error"}[5m]))
            /
            sum(rate(llm_api_calls_total[5m]))
          ) > 0.1
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High LLM API error rate detected"
          description: "LLM API error rate is {{ $value | humanizePercentage }} over the last 5 minutes"
      
      # High Latency
      - alert: HighLLMLatency
        expr: |
          histogram_quantile(0.95, rate(llm_api_latency_seconds_bucket[5m])) > 10
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High LLM API latency detected"
          description: "95th percentile LLM latency is {{ $value }}s"
      
      # High Cost
      - alert: HighLLMCost
        expr: |
          sum(rate(llm_cost_usd_total[1h])) > 10
        for: 1h
        labels:
          severity: warning
        annotations:
          summary: "High LLM API cost detected"
          description: "LLM costs are ${{ $value }}/hour"
      
      # Low Cache Hit Rate
      - alert: LowLLMCacheHitRate
        expr: llm_cache_hit_rate < 20
        for: 15m
        labels:
          severity: info
        annotations:
          summary: "Low LLM cache hit rate"
          description: "Cache hit rate is {{ $value }}%"
      
      # Circuit Breaker Open
      - alert: CircuitBreakerOpen
        expr: circuit_breaker_state > 0
        for: 2m
        labels:
          severity: warning
        annotations:
          summary: "Circuit breaker is open"
          description: "Circuit breaker {{ $labels.circuit_name }} is in {{ $value }} state"
      
      # Crawler Rate Limited
      - alert: CrawlerRateLimited
        expr: |
          sum(rate(crawler_requests_total{status="rate_limited"}[5m])) > 5
        for: 5m
        labels:
          severity: info
        annotations:
          summary: "Crawler is being rate limited"
          description: "{{ $labels.crawler }} is being rate limited by {{ $labels.domain }}"
"""
