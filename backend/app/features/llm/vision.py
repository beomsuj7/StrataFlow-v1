"""
Vision API Service (Experimental)

Analyze chart images using GPT-4V for visual pattern recognition.
Experimental feature for detecting technical patterns, support/resistance levels,
and trend analysis through computer vision.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
import base64
from pathlib import Path
import io
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class VisionAnalysisService:
    """
    Vision API Service for chart pattern recognition
    
    Uses GPT-4V (Vision) to analyze chart images and detect:
    - Technical patterns (head & shoulders, triangles, etc.)
    - Support/resistance levels
    - Trend analysis
    - Volume patterns
    
    [WARN] EXPERIMENTAL: This feature is experimental and should not
    be used as the sole basis for trading decisions.
    """
    
    def __init__(
        self,
        openai_api_key: Optional[str] = None,
        model: str = "gpt-4-vision-preview",
        max_tokens: int = 500,
    ):
        """
        Initialize vision analysis service
        
        Args:
            openai_api_key: OpenAI API key
            model: Model to use (must support vision)
            max_tokens: Maximum tokens for response
        """
        self.api_key = openai_api_key
        self.model = model
        self.max_tokens = max_tokens
        
        # Lazy load OpenAI client
        self._client = None
    
    def _get_client(self):
        """Lazy load OpenAI client"""
        if self._client is None:
            try:
                from openai import AsyncOpenAI
                self._client = AsyncOpenAI(api_key=self.api_key)
            except ImportError:
                logger.error("OpenAI library not installed. Run: pip install openai")
                raise
        
        return self._client
    
    def _encode_image(self, image_path: str) -> str:
        """
        Encode image to base64 (sync -- use _encode_image_async for async contexts)
        
        Args:
            image_path: Path to image file
            
        Returns:
            Base64 encoded image string
        """
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')

    async def _encode_image_async(self, image_path: str) -> str:
        """Encode image to base64 without blocking the event loop."""
        import asyncio
        return await asyncio.to_thread(self._encode_image, image_path)
    
    def _encode_image_bytes(self, image_bytes: bytes) -> str:
        """
        Encode image bytes to base64
        
        Args:
            image_bytes: Image bytes
            
        Returns:
            Base64 encoded image string
        """
        return base64.b64encode(image_bytes).decode('utf-8')
    
    async def analyze_chart(
        self,
        image_path: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        image_url: Optional[str] = None,
        symbol: Optional[str] = None,
        timeframe: str = "1D",
        analysis_focus: str = "patterns",
    ) -> Dict[str, Any]:
        """
        Analyze chart image using GPT-4V
        
        Args:
            image_path: Path to chart image file
            image_bytes: Chart image as bytes
            image_url: URL to chart image
            symbol: Stock symbol
            timeframe: Chart timeframe
            analysis_focus: Focus area (patterns, levels, trends, volume)
            
        Returns:
            Analysis result with detected patterns and insights
        """
        if not any([image_path, image_bytes, image_url]):
            return {
                "success": False,
                "error": "Must provide image_path, image_bytes, or image_url",
            }
        
        # Prepare image data
        if image_url:
            image_data = {
                "type": "image_url",
                "image_url": {"url": image_url},
            }
        else:
            # Encode image to base64
            if image_path:
                base64_image = await self._encode_image_async(image_path)
            else:
                base64_image = self._encode_image_bytes(image_bytes)
            
            image_data = {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{base64_image}",
                },
            }
        
        # Construct prompt based on analysis focus
        prompt = self._build_analysis_prompt(
            symbol=symbol,
            timeframe=timeframe,
            focus=analysis_focus,
        )
        
        # Call GPT-4V
        try:
            client = self._get_client()
            
            response = await client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            image_data,
                        ],
                    }
                ],
                max_tokens=self.max_tokens,
            )
            
            analysis_text = response.choices[0].message.content
            
            # Parse response
            result = self._parse_analysis(analysis_text, analysis_focus)
            
            result.update({
                "success": True,
                "symbol": symbol,
                "timeframe": timeframe,
                "analysis_focus": analysis_focus,
                "raw_analysis": analysis_text,
                "timestamp": datetime.now(KST).isoformat(),
            })
            
            logger.info(f"Chart analysis completed for {symbol or 'unknown'}")
            
            return result
        
        except Exception as e:
            logger.error(f"Chart analysis failed: {e}")
            return {
                "success": False,
                "error": str(e),
            }
    
    def _build_analysis_prompt(
        self,
        symbol: Optional[str],
        timeframe: str,
        focus: str,
    ) -> str:
        """
        Build analysis prompt based on focus
        
        Args:
            symbol: Stock symbol
            timeframe: Chart timeframe
            focus: Analysis focus
            
        Returns:
            Prompt string
        """
        symbol_text = f"for {symbol} " if symbol else ""
        
        base_prompt = f"""You are a professional technical analyst. Analyze this stock chart {symbol_text}(timeframe: {timeframe}).

"""
        
        if focus == "patterns":
            prompt = base_prompt + """Identify any technical chart patterns such as:
- Head and Shoulders (bullish/bearish)
- Double/Triple Top or Bottom
- Triangles (ascending/descending/symmetrical)
- Flags and Pennants
- Cup and Handle
- Wedges

For each pattern found, provide:
1. Pattern name
2. Pattern status (forming/completed)
3. Bullish or bearish signal
4. Key price levels
5. Confidence level (1-10)
"""
        
        elif focus == "levels":
            prompt = base_prompt + """Identify key support and resistance levels:
- Major support levels (where price bounced multiple times)
- Major resistance levels (where price was rejected)
- Current price position relative to these levels
- Strength of each level (weak/moderate/strong)
- Potential breakout zones

Provide specific price levels with confidence ratings.
"""
        
        elif focus == "trends":
            prompt = base_prompt + """Analyze the overall trend:
- Primary trend direction (uptrend/downtrend/sideways)
- Trend strength (weak/moderate/strong)
- Trend channels or trendlines
- Moving averages alignment
- Potential trend reversals
- Momentum indicators

Assess if the trend is likely to continue or reverse.
"""
        
        elif focus == "volume":
            prompt = base_prompt + """Analyze volume patterns:
- Volume trend (increasing/decreasing)
- Volume spikes and their significance
- Volume at key price levels
- Divergence between price and volume
- Accumulation or distribution patterns

Relate volume analysis to price action.
"""
        
        else:
            prompt = base_prompt + """Provide a comprehensive technical analysis covering:
1. Chart patterns
2. Support/resistance levels
3. Trend analysis
4. Volume patterns
5. Overall technical outlook (bullish/bearish/neutral)
6. Key price levels to watch

Be specific with price levels and patterns.
"""
        
        prompt += "\n\nProvide your analysis in a structured format with clear, actionable insights."
        
        return prompt
    
    def _parse_analysis(
        self,
        analysis_text: str,
        focus: str,
    ) -> Dict[str, Any]:
        """
        Parse analysis text into structured format
        
        Args:
            analysis_text: Raw analysis text
            focus: Analysis focus
            
        Returns:
            Parsed analysis dictionary
        """
        # Simple parsing - in production use more sophisticated NLP
        
        result = {
            "patterns": [],
            "levels": {},
            "trend": {},
            "volume_analysis": {},
            "summary": "",
        }
        
        lines = analysis_text.split('\n')
        
        # Extract patterns
        pattern_keywords = [
            'head and shoulders', 'double top', 'double bottom',
            'triangle', 'flag', 'pennant', 'cup and handle', 'wedge'
        ]
        
        for line in lines:
            line_lower = line.lower()
            for keyword in pattern_keywords:
                if keyword in line_lower:
                    result['patterns'].append({
                        "pattern": keyword.title(),
                        "description": line.strip(),
                    })
        
        # Extract trend info
        if 'uptrend' in analysis_text.lower():
            result['trend']['direction'] = 'uptrend'
        elif 'downtrend' in analysis_text.lower():
            result['trend']['direction'] = 'downtrend'
        else:
            result['trend']['direction'] = 'sideways'
        
        # Extract bullish/bearish sentiment
        bullish_count = analysis_text.lower().count('bullish')
        bearish_count = analysis_text.lower().count('bearish')
        
        if bullish_count > bearish_count:
            result['sentiment'] = 'bullish'
        elif bearish_count > bullish_count:
            result['sentiment'] = 'bearish'
        else:
            result['sentiment'] = 'neutral'
        
        # Use first paragraph as summary
        paragraphs = [p.strip() for p in analysis_text.split('\n\n') if p.strip()]
        if paragraphs:
            result['summary'] = paragraphs[0]
        
        return result
    
    async def batch_analyze_charts(
        self,
        chart_configs: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Analyze multiple charts in batch
        
        Args:
            chart_configs: List of chart config dicts
            
        Returns:
            List of analysis results
        """
        results = []
        
        for config in chart_configs:
            result = await self.analyze_chart(**config)
            results.append(result)
        
        logger.info(f"Completed batch analysis of {len(chart_configs)} charts")
        
        return results
    
    async def compare_charts(
        self,
        chart1_path: str,
        chart2_path: str,
        symbol1: Optional[str] = None,
        symbol2: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Compare two charts side-by-side
        
        Args:
            chart1_path: Path to first chart
            chart2_path: Path to second chart
            symbol1: Symbol for first chart
            symbol2: Symbol for second chart
            
        Returns:
            Comparison analysis
        """
        # Encode both images (use async to avoid blocking event loop)
        import asyncio
        base64_image1, base64_image2 = await asyncio.gather(
            self._encode_image_async(chart1_path),
            self._encode_image_async(chart2_path),
        )
        
        prompt = f"""Compare these two stock charts side-by-side.

Chart 1: {symbol1 or 'Unknown'}
Chart 2: {symbol2 or 'Unknown'}

Analyze:
1. Similarity in patterns
2. Relative strength/weakness
3. Correlation in movements
4. Which chart shows more bullish/bearish signals
5. Any divergence or convergence

Provide a comparison summary with actionable insights.
"""
        
        try:
            client = self._get_client()
            
            response = await client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{base64_image1}",
                                },
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{base64_image2}",
                                },
                            },
                        ],
                    }
                ],
                max_tokens=self.max_tokens,
            )
            
            comparison_text = response.choices[0].message.content
            
            return {
                "success": True,
                "symbol1": symbol1,
                "symbol2": symbol2,
                "comparison": comparison_text,
                "timestamp": datetime.now(KST).isoformat(),
            }
        
        except Exception as e:
            logger.error(f"Chart comparison failed: {e}")
            return {
                "success": False,
                "error": str(e),
            }
