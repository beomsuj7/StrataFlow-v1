"""
Entity Extraction (NER) Service
================================

Extracts stock names and codes from news text using LLM-based NER.

Features:
- Detects Korean and English stock names in text
- Maps company names to standard stock codes (e.g., "삼성전자" -> "005930")
- Uses fuzzy matching for robustness
- Leverages LLM for context-aware entity recognition

Architecture:
1. LLM extracts candidate company names from text
2. Fuzzy match against stock master database
3. Return list of matched stock codes with confidence scores

Use Cases:
- Automatically tag news articles with related stocks
- Build stock-news relationship graph
- Enable stock-based news filtering
"""

from typing import List, Dict, Optional, Set, Tuple
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
import asyncio
import re

from shared.core.logger import get_logger
from shared.clients.llm.base import LLMProvider
from shared.database.stock_master_utils import get_stock_master
import pandas as pd

logger = get_logger(__name__)


@dataclass
class ExtractedEntity:
    """
    Represents an extracted stock entity with mapping information
    """
    detected_name: str  # Name found in text (e.g., "삼성전자", "Samsung", "SK하이닉스")
    stock_code: str  # 6-digit stock code (e.g., "005930")
    stock_name: str  # Official stock name from master data
    confidence: float  # Matching confidence (0.0-1.0)
    match_type: str  # "exact", "fuzzy", "partial"
    
    def to_dict(self) -> dict:
        return {
            "detected_name": self.detected_name,
            "stock_code": self.stock_code,
            "stock_name": self.stock_name,
            "confidence": self.confidence,
            "match_type": self.match_type
        }


class EntityExtractor:
    """
    LLM-powered Named Entity Recognition for Korean stocks.
    
    Uses a two-stage approach:
    1. LLM identifies potential company mentions
    2. Fuzzy matching maps to official stock codes
    
    Example:
        >>> extractor = EntityExtractor(llm_provider)
        >>> entities = await extractor.extract_from_text(
        ...     "삼성전자와 SK하이닉스가 반도체 시장을 주도하고 있다."
        ... )
        >>> print(entities[0].stock_code)  # "005930" (삼성전자)
    """
    
    def __init__(
        self,
        llm_provider: LLMProvider,
        fuzzy_threshold: float = 0.75,
        cache_ttl_seconds: int = 3600
    ):
        """
        Initialize entity extractor.
        
        Args:
            llm_provider: LLM client for entity extraction
            fuzzy_threshold: Minimum similarity score for fuzzy matching
            cache_ttl_seconds: How long to cache stock master data
        """
        self.llm = llm_provider
        self.fuzzy_threshold = fuzzy_threshold
        self.cache_ttl = cache_ttl_seconds
        
        # Stock master cache
        self._stock_master_cache: Optional[pd.DataFrame] = None
        self._cache_timestamp: Optional[datetime] = None
        
        logger.info(
            "EntityExtractor initialized",
            fuzzy_threshold=fuzzy_threshold,
            cache_ttl=cache_ttl_seconds
        )
    
    def _get_stock_master(self) -> pd.DataFrame:
        """
        Get stock master data with caching.
        
        Returns:
            DataFrame with columns: code, name, market
        """
        now = datetime.now()
        
        # Check cache validity
        if self._stock_master_cache is not None and self._cache_timestamp is not None:
            age = (now - self._cache_timestamp).total_seconds()
            if age < self.cache_ttl:
                logger.debug("Using cached stock master", age_seconds=age)
                return self._stock_master_cache
        
        # Reload cache
        logger.info("Reloading stock master data...")
        
        try:
            # Load KOSPI and KOSDAQ
            kospi = get_stock_master("kospi")
            kosdaq = get_stock_master("kosdaq")
            
            # Combine and standardize
            combined = pd.concat([kospi, kosdaq], ignore_index=True)
            
            # Ensure required columns
            if "단축코드" in combined.columns:
                combined = combined.rename(columns={"단축코드": "code"})
            if "한글명" in combined.columns:
                combined = combined.rename(columns={"한글명": "name"})
            
            # Filter valid entries
            combined = combined[combined["code"].notna()]
            combined = combined[combined["name"].notna()]
            
            self._stock_master_cache = combined
            self._cache_timestamp = now
            
            logger.info(f"Stock master loaded", total_stocks=len(combined))
            return combined
            
        except Exception as e:
            logger.error(f"Failed to load stock master", error=str(e))
            # Return empty dataframe as fallback
            return pd.DataFrame(columns=["code", "name"])
    
    async def extract_from_text(
        self,
        text: str,
        max_entities: int = 10
    ) -> List[ExtractedEntity]:
        """
        Extract stock entities from text.
        
        Args:
            text: Input text (news article, social media post, etc.)
            max_entities: Maximum number of entities to return
            
        Returns:
            List of extracted entities sorted by confidence
        """
        if not text or len(text.strip()) == 0:
            return []
        
        logger.info("Extracting entities from text", text_length=len(text))
        
        # Stage 1: LLM entity extraction
        candidate_names = await self._llm_extract_entities(text)
        
        if not candidate_names:
            logger.info("No entities detected by LLM")
            return []
        
        logger.info(f"LLM detected {len(candidate_names)} candidates", candidates=candidate_names)
        
        # Stage 2: Fuzzy matching to stock codes
        stock_master = self._get_stock_master()
        entities = []
        
        for candidate in candidate_names:
            matched = self._fuzzy_match_stock(candidate, stock_master)
            if matched:
                entities.append(matched)
        
        # Sort by confidence and deduplicate
        entities = self._deduplicate_entities(entities)
        entities = sorted(entities, key=lambda e: e.confidence, reverse=True)
        
        # Limit results
        entities = entities[:max_entities]
        
        logger.info(f"Extracted {len(entities)} entities", codes=[e.stock_code for e in entities])
        return entities
    
    async def _llm_extract_entities(self, text: str) -> List[str]:
        """
        Use LLM to extract company names from text.
        
        Args:
            text: Input text
            
        Returns:
            List of detected company names
        """
        try:
            # Use the LLM's extract_entities method to get company names
            entities_dict = await self.llm.extract_entities(
                text=text,
                entity_types=["COMPANY", "ORG", "ORGANIZATION"]  # Request company/organization entities
            )
            
            # Extract company names from the result
            company_names = []
            for entity_type in ["COMPANY", "ORG", "ORGANIZATION"]:
                if entity_type in entities_dict:
                    company_names.extend(entities_dict[entity_type])
            
            # Deduplicate while preserving order
            seen = set()
            unique_names = []
            for name in company_names:
                name_clean = name.strip()
                if name_clean and name_clean not in seen:
                    seen.add(name_clean)
                    unique_names.append(name_clean)
            
            return unique_names[:20]  # Limit to prevent abuse
            
        except Exception as e:
            logger.error(f"LLM extraction failed", error=str(e))
            # Fallback: Use simple regex for common Korean company patterns
            return self._regex_fallback_extraction(text)
    
    def _regex_fallback_extraction(self, text: str) -> List[str]:
        """
        Simple regex-based entity extraction as fallback.
        
        Detects common Korean company name patterns.
        """
        patterns = [
            r"([가-힣A-Za-z]+(?:전자|반도체|바이오|제약|화학|중공업|건설|금융|증권|은행|카드|생명|화재|손해보험))",
            r"(SK[가-힣A-Za-z]*)",
            r"(LG[가-힣A-Za-z]*)",
            r"(삼성[가-힣A-Za-z]*)",
            r"(현대[가-힣A-Za-z]*)",
            r"(KT[가-힣A-Za-z]*)",
        ]
        
        detected = set()
        for pattern in patterns:
            matches = re.findall(pattern, text)
            detected.update(matches)
        
        logger.debug(f"Regex fallback detected {len(detected)} candidates", candidates=list(detected))
        return list(detected)[:10]
    
    def _fuzzy_match_stock(
        self,
        candidate: str,
        stock_master: pd.DataFrame
    ) -> Optional[ExtractedEntity]:
        """
        Match candidate name to stock master database using pre-indexed lookups.

        Uses dict-based O(1) exact/partial matching first, falling back to
        SequenceMatcher only on the subset that passed an initial length filter.
        """
        if stock_master.empty:
            return None

        candidate_lower = candidate.lower().strip()

        # --- Build lookup indexes once per DataFrame (cached on the frame) ---
        _idx_attr = "_entity_extractor_index"
        if not hasattr(stock_master, _idx_attr) or getattr(stock_master, _idx_attr) is None:
            exact_map: dict[str, tuple[str, str]] = {}  # lower_name -> (code, name)
            entries: list[tuple[str, str, str]] = []      # (lower_name, code, name)
            for _, row in stock_master.iterrows():
                name = str(row.get("name", "")).strip()
                code = str(row.get("code", "")).strip()
                if name and code:
                    name_lower = name.lower()
                    exact_map[name_lower] = (code, name)
                    entries.append((name_lower, code, name))
            try:
                object.__setattr__(stock_master, _idx_attr, (exact_map, entries))
            except (TypeError, AttributeError):
                pass  # frozen frame -- rebuild each call
            idx = (exact_map, entries)
        else:
            idx = getattr(stock_master, _idx_attr)

        exact_map, entries = idx

        # 1. O(1) exact match
        if candidate_lower in exact_map:
            code, name = exact_map[candidate_lower]
            return ExtractedEntity(
                detected_name=candidate,
                stock_code=code,
                stock_name=name,
                confidence=1.0,
                match_type="exact",
            )

        # 2. Partial + fuzzy -- iterate, but skip SequenceMatcher when lengths diverge too much
        best_match = None
        best_score = 0.0
        match_type = "fuzzy"
        cand_len = len(candidate_lower)

        for stock_name_lower, stock_code, stock_name in entries:
            # Partial (substring)
            if candidate_lower in stock_name_lower or stock_name_lower in candidate_lower:
                score = cand_len / max(cand_len, len(stock_name_lower))
                if score > best_score:
                    best_score = score
                    best_match = (candidate, stock_code, stock_name)
                    match_type = "partial"

            # Skip expensive SequenceMatcher if length ratio is too low
            sn_len = len(stock_name_lower)
            if min(cand_len, sn_len) / max(cand_len, sn_len) < self.fuzzy_threshold:
                continue

            similarity = SequenceMatcher(None, candidate_lower, stock_name_lower).ratio()
            if similarity > best_score:
                best_score = similarity
                best_match = (candidate, stock_code, stock_name)
                match_type = "fuzzy"

        if best_match and best_score >= self.fuzzy_threshold:
            return ExtractedEntity(
                detected_name=best_match[0],
                stock_code=best_match[1],
                stock_name=best_match[2],
                confidence=best_score,
                match_type=match_type,
            )

        return None
    
    def _deduplicate_entities(self, entities: List[ExtractedEntity]) -> List[ExtractedEntity]:
        """
        Remove duplicate entities (keep highest confidence).
        
        Args:
            entities: List of entities
            
        Returns:
            Deduplicated list
        """
        seen_codes = {}
        
        for entity in entities:
            code = entity.stock_code
            if code not in seen_codes or entity.confidence > seen_codes[code].confidence:
                seen_codes[code] = entity
        
        return list(seen_codes.values())
