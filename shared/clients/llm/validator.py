"""
LLM Hallucination Validator

Verify LLM-generated content for factual accuracy and detect hallucinations.
Uses multiple validation strategies including secondary LLM checks,
database lookups, and external API verification.
"""
from typing import Dict, Any, Optional, List, Literal
from datetime import datetime, timezone
import re
import json
from shared.core.logger import get_logger

from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession

from shared.clients.llm.base import LLMProvider
from shared.core.timezone import KST

logger = get_logger(__name__)


ValidationResult = Dict[str, Any]


def _get_default_llm() -> Optional[LLMProvider]:
    """Create the default LLM adapter based on settings (OpenRouter / Gemini / OpenAI / Claude)."""
    try:
        from shared.core.config import settings
        provider = getattr(settings, "llm_provider", "openrouter").lower()
        if provider == "openrouter":
            key = getattr(settings, "openrouter_api_key", None)
            if key:
                from shared.clients.llm.openrouter_adapter import OpenRouterAdapter
                models = getattr(settings, "openrouter_models", None)
                return OpenRouterAdapter(api_key=key, models=models)
        elif provider == "gemini":
            key = getattr(settings, "gemini_api_key", None)
            if key:
                from shared.clients.llm.gemini_adapter import GeminiAdapter
                return GeminiAdapter(api_key=key, model=getattr(settings, "llm_model", "gemini-2.0-flash"))
        elif provider == "claude":
            key = getattr(settings, "claude_api_key", None)
            if key:
                from shared.clients.llm.claude_adapter import ClaudeAdapter
                return ClaudeAdapter(api_key=key, model=getattr(settings, "llm_model", "claude-3-sonnet-20240229"))
        else:  # openai
            key = getattr(settings, "openai_api_key", None)
            if key:
                from shared.clients.llm.openai_adapter import OpenAIAdapter
                return OpenAIAdapter(api_key=key, model=getattr(settings, "llm_model", "gpt-4"))
    except Exception as e:
        logger.warning(f"Failed to create default LLM adapter: {e}")
    return None


class HallucinationValidator:
    """
    LLM Hallucination Validator
    
    Detects and prevents hallucinations in LLM outputs by:
    1. Cross-referencing with ground truth data
    2. Secondary LLM verification
    3. Confidence scoring
    4. Logical consistency checks
    """
    
    def __init__(
        self,
        session: Session,
        llm_adapter: Optional[LLMProvider] = None,
        api_key: Optional[str] = None,
        confidence_threshold: float = 0.7,
    ):
        """
        Initialize hallucination validator
        
        Args:
            session: Database session for ground truth lookup
            llm_adapter: LLM client adapter
            api_key: API key (ignored when _get_default_llm is used)
            confidence_threshold: Minimum confidence for acceptance
        """
        self.session = session
        self.confidence_threshold = confidence_threshold
        
        # Initialize LLM for secondary verification
        if llm_adapter is None:
            self.llm = _get_default_llm()
        else:
            self.llm = llm_adapter
    
    async def validate(
        self,
        statement: str,
        context: Optional[Dict[str, Any]] = None,
        validation_type: Literal["fact", "numeric", "reference"] = "fact",
    ) -> ValidationResult:
        """
        Validate an LLM-generated statement
        
        Args:
            statement: Statement to validate
            context: Additional context for validation
            validation_type: Type of validation to perform
            
        Returns:
            Validation result with confidence score
        """
        context = context or {}
        
        # Extract claims from statement
        claims = self._extract_claims(statement)
        
        logger.info(f"Validating {len(claims)} claims from statement")
        
        # Validate each claim
        claim_results = []
        for claim in claims:
            result = await self._validate_claim(
                claim=claim,
                context=context,
                validation_type=validation_type,
            )
            claim_results.append(result)
        
        # Aggregate results
        avg_confidence = sum(r['confidence'] for r in claim_results) / len(claim_results) if claim_results else 0.0
        
        validated = avg_confidence >= self.confidence_threshold
        
        return {
            "validated": validated,
            "confidence": avg_confidence,
            "statement": statement,
            "claims": claim_results,
            "validation_method": validation_type,
            "timestamp": datetime.now(KST).isoformat(),
        }
    
    def _extract_claims(self, statement: str) -> List[str]:
        """
        Extract individual factual claims from statement
        
        Args:
            statement: Input statement
            
        Returns:
            List of atomic claims
        """
        # Simple sentence splitting for now
        # In production, use NLP library for better parsing
        
        # Split on sentence boundaries
        sentences = re.split(r'[.!?]+', statement)
        
        claims = [s.strip() for s in sentences if s.strip()]
        
        logger.debug(f"Extracted {len(claims)} claims")
        
        return claims
    
    async def _validate_claim(
        self,
        claim: str,
        context: Dict[str, Any],
        validation_type: str,
    ) -> Dict[str, Any]:
        """
        Validate a single claim
        
        Args:
            claim: Claim to validate
            context: Context dictionary
            validation_type: Validation type
            
        Returns:
            Claim validation result
        """
        validation_results = []
        
        # 1. Database verification
        db_result = await self._verify_with_database(claim, context)
        if db_result:
            validation_results.append(db_result)
        
        # 2. Numeric consistency check
        if validation_type == "numeric":
            numeric_result = self._verify_numeric_consistency(claim)
            if numeric_result:
                validation_results.append(numeric_result)
        
        # 3. Secondary LLM verification
        if self.llm:
            llm_result = await self._verify_with_secondary_llm(claim, context)
            if llm_result:
                validation_results.append(llm_result)
        
        # Aggregate confidence
        if validation_results:
            avg_confidence = sum(r['confidence'] for r in validation_results) / len(validation_results)
            validated = all(r['validated'] for r in validation_results)
        else:
            avg_confidence = 0.5  # Neutral confidence if no verification
            validated = False
        
        return {
            "claim": claim,
            "validated": validated,
            "confidence": avg_confidence,
            "verifications": validation_results,
        }
    
    async def _verify_with_database(
        self,
        claim: str,
        context: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify claim against database ground truth
        
        Args:
            claim: Claim to verify
            context: Context with entity references
            
        Returns:
            Verification result or None
        """
        # Extract entities from context
        symbol = context.get('symbol')
        date = context.get('date')
        
        if not symbol:
            return None
        
        # Check if claim mentions specific metrics we can verify
        metrics_map = {
            'price': 'close',
            'volume': 'volume',
            'market cap': 'market_cap',
            'eps': 'eps',
            'dividend': 'dividend',
        }
        
        found_metric = None
        for keyword, db_field in metrics_map.items():
            if keyword in claim.lower():
                found_metric = db_field
                break
        
        if not found_metric:
            return None
        
        # Query database for ground truth
        try:
            query = f"""
            SELECT {found_metric}
            FROM stocks
            WHERE symbol = :symbol
            LIMIT 1;
            """
            
            if isinstance(self.session, AsyncSession):
                result = await self.session.execute(query, {"symbol": symbol})
                row = result.fetchone()
            else:
                result = self.session.execute(query, {"symbol": symbol})
                row = result.fetchone()
            
            if row:
                ground_truth = getattr(row, found_metric)
                
                # Extract number from claim
                claim_numbers = re.findall(r'[\d,]+\.?\d*', claim)
                
                if claim_numbers:
                    claim_value = float(claim_numbers[0].replace(',', ''))
                    
                    # Compare with tolerance
                    tolerance = 0.05  # 5% tolerance
                    lower_bound = ground_truth * (1 - tolerance)
                    upper_bound = ground_truth * (1 + tolerance)
                    
                    validated = lower_bound <= claim_value <= upper_bound
                    confidence = 0.9 if validated else 0.3
                    
                    return {
                        "method": "database",
                        "validated": validated,
                        "confidence": confidence,
                        "ground_truth": ground_truth,
                        "claim_value": claim_value,
                        "metric": found_metric,
                    }
        
        except Exception as e:
            logger.error(f"Database verification failed: {e}")
        
        return None
    
    def _verify_numeric_consistency(self, claim: str) -> Optional[Dict[str, Any]]:
        """
        Verify numeric consistency in claim
        
        Args:
            claim: Claim to verify
            
        Returns:
            Verification result or None
        """
        # Extract all numbers
        numbers = re.findall(r'[\d,]+\.?\d*', claim)
        
        if len(numbers) < 2:
            return None
        
        # Check for percentage calculations
        if '%' in claim or 'percent' in claim.lower():
            try:
                values = [float(n.replace(',', '')) for n in numbers]
                
                # Check if percentage calculation is correct
                # Example: "increased from 100 to 120, a 20% gain"
                if len(values) >= 3:
                    base = values[0]
                    new_val = values[1]
                    claimed_pct = values[2]
                    
                    actual_pct = ((new_val - base) / base) * 100
                    
                    # Allow 1% tolerance for rounding
                    validated = abs(actual_pct - claimed_pct) < 1.0
                    confidence = 0.95 if validated else 0.2
                    
                    return {
                        "method": "numeric_consistency",
                        "validated": validated,
                        "confidence": confidence,
                        "actual_percentage": actual_pct,
                        "claimed_percentage": claimed_pct,
                    }
            
            except Exception as e:
                logger.error(f"Numeric consistency check failed: {e}")
        
        return None
    
    async def _verify_with_secondary_llm(
        self,
        claim: str,
        context: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """
        Use secondary LLM for verification
        
        Args:
            claim: Claim to verify
            context: Context dictionary
            
        Returns:
            Verification result or None
        """
        if not self.llm:
            return None
        
        # Construct verification prompt
        context_str = json.dumps(context, indent=2) if context else "No context provided"
        
        verification_prompt = f"""You are a fact-checking assistant. Verify the following claim for accuracy.

Claim: "{claim}"

Context:
{context_str}

Evaluate if this claim is:
1. Factually accurate
2. Logically consistent
3. Not contradictory

Respond in JSON format:
{{
    "validated": true/false,
    "confidence": 0.0-1.0,
    "reasoning": "brief explanation"
}}
"""
        
        try:
            response = await self.llm.generate(
                prompt=verification_prompt,
                max_tokens=150,
                temperature=0.1,  # Low temperature for consistency
            )
            
            # Parse JSON response
            response_clean = response.content.strip()
            if response_clean.startswith('```json'):
                response_clean = response_clean[7:]
            if response_clean.endswith('```'):
                response_clean = response_clean[:-3]
            
            result = json.loads(response_clean)
            
            return {
                "method": "secondary_llm",
                "validated": result.get('validated', False),
                "confidence": result.get('confidence', 0.5),
                "reasoning": result.get('reasoning', ''),
            }
        
        except Exception as e:
            logger.error(f"Secondary LLM verification failed: {e}")
        
        return None
    
    async def validate_financial_metrics(
        self,
        symbol: str,
        metrics: Dict[str, float],
    ) -> ValidationResult:
        """
        Validate financial metrics against database
        
        Args:
            symbol: Stock symbol
            metrics: Dictionary of metric_name -> value
            
        Returns:
            Validation result
        """
        query = """
        SELECT *
        FROM stocks
        WHERE symbol = :symbol
        LIMIT 1;
        """
        
        try:
            if isinstance(self.session, AsyncSession):
                result = await self.session.execute(query, {"symbol": symbol})
                row = result.fetchone()
            else:
                result = self.session.execute(query, {"symbol": symbol})
                row = result.fetchone()
            
            if not row:
                return {
                    "validated": False,
                    "confidence": 0.0,
                    "error": f"Symbol {symbol} not found in database",
                }
            
            # Compare each metric
            validations = []
            for metric_name, claimed_value in metrics.items():
                if hasattr(row, metric_name):
                    ground_truth = getattr(row, metric_name)
                    
                    if ground_truth is not None:
                        # Check within 5% tolerance
                        tolerance = 0.05
                        lower = ground_truth * (1 - tolerance)
                        upper = ground_truth * (1 + tolerance)
                        
                        validated = lower <= claimed_value <= upper
                        confidence = 0.95 if validated else 0.1
                        
                        validations.append({
                            "metric": metric_name,
                            "validated": validated,
                            "confidence": confidence,
                            "ground_truth": ground_truth,
                            "claimed_value": claimed_value,
                            "difference_pct": ((claimed_value - ground_truth) / ground_truth * 100),
                        })
            
            avg_confidence = sum(v['confidence'] for v in validations) / len(validations) if validations else 0.0
            all_validated = all(v['validated'] for v in validations)
            
            return {
                "validated": all_validated,
                "confidence": avg_confidence,
                "symbol": symbol,
                "metrics": validations,
                "timestamp": datetime.now(KST).isoformat(),
            }
        
        except Exception as e:
            logger.error(f"Financial metrics validation failed: {e}")
            return {
                "validated": False,
                "confidence": 0.0,
                "error": str(e),
            }
    
    async def close(self):
        """Close resources"""
        if self.llm:
            await self.llm.close()
