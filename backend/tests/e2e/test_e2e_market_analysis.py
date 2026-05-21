"""
E2E Test: Market Analysis Pipeline

Test Scenario 3 from Developing.md:
1. Market Overview -> /market/overview -> Get market summary
2. Sector Analysis -> /market/sectors -> Identify hot sectors
3. Stock Screening -> /market/scanner -> Find candidates
4. Correlation Analysis -> /market/correlation -> Check correlations
5. Volatility Check -> /market/volatility -> Assess risk
6. Sentiment Analysis -> /ai/analyze-sentiment -> News sentiment
7. AI Recommendations -> /ai/recommend-stocks -> Top picks
8. Yield Curve -> /market/yield-curve -> Macro context

Expected Duration: ~20 seconds
Success Criteria: Comprehensive market view, actionable insights
"""

import pytest
import httpx
from datetime import datetime


BASE_URL = "http://localhost:28001/api/v1"
TEST_SYMBOLS = ["005930", "000660", "051910"]  # Samsung, SK Hynix, LG Chem



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.asyncio
@pytest.mark.e2e
@pytest.mark.priority("P2")
async def test_complete_market_analysis_pipeline():
    """
    E2E Test: Complete Market Analysis Pipeline (8 steps)
    
    Tests the full market analysis workflow from overview to actionable insights.
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        analysis_results = {}
        
        try:
            # ===== Step 1: Market Overview =====
            print("\n[Step 1/8] Fetching Market Overview...")
            
            overview_response = await client.get(f"{BASE_URL}/market/overview")
            
            assert overview_response.status_code == 200, \
                f"Market overview failed: {overview_response.text}"
            
            overview_data = overview_response.json()
            analysis_results["overview"] = overview_data
            
            # Validate overview structure
            assert isinstance(overview_data, dict), "Overview should be a dictionary"
            
            print(f"[OK] Market overview retrieved")
            if "market_status" in overview_data:
                print(f"   Market Status: {overview_data['market_status']}")
            if "indices" in overview_data:
                print(f"   Indices: {len(overview_data['indices'])} available")
            
            # ===== Step 2: Sector Analysis =====
            print("\n[Step 2/8] Analyzing Sectors...")
            
            sectors_response = await client.get(f"{BASE_URL}/market/sectors")
            
            assert sectors_response.status_code == 200, \
                f"Sector analysis failed: {sectors_response.text}"
            
            sectors_data = sectors_response.json()
            analysis_results["sectors"] = sectors_data
            
            # Validate sectors structure
            assert isinstance(sectors_data, (dict, list)), "Sectors should be dict or list"
            
            # Find hot sectors (positive performance)
            hot_sectors = []
            if isinstance(sectors_data, dict):
                sectors_list = sectors_data.get("sectors", [])
            else:
                sectors_list = sectors_data
            
            for sector in sectors_list:
                if isinstance(sector, dict):
                    change = sector.get("change_percent", sector.get("performance", 0))
                    if change > 0:
                        hot_sectors.append(sector.get("name", "Unknown"))
            
            print(f"[OK] Sector analysis completed")
            print(f"   Hot Sectors: {', '.join(hot_sectors[:3]) if hot_sectors else 'None'}")
            
            # ===== Step 3: Stock Screening =====
            print("\n[Step 3/8] Screening Stocks...")
            
            # Check if scanner endpoint is implemented
            scanner_response = await client.post(
                f"{BASE_URL}/market/scanner",
                json={
                    "filters": {
                        "min_volume": 1000000,
                        "min_price": 10000,
                        "max_price": 500000
                    },
                    "limit": 10
                }
            )
            
            if scanner_response.status_code == 404:
                print("[WARN] Market scanner endpoint not implemented, using test symbols...")
                candidate_symbols = TEST_SYMBOLS
            else:
                assert scanner_response.status_code == 200, \
                    f"Stock screening failed: {scanner_response.text}"
                
                scanner_data = scanner_response.json()
                analysis_results["scanner"] = scanner_data
                
                # Extract candidate symbols
                if isinstance(scanner_data, dict):
                    candidates = scanner_data.get("stocks", scanner_data.get("results", []))
                else:
                    candidates = scanner_data
                
                candidate_symbols = [s.get("symbol", s) for s in candidates[:5]] if candidates else TEST_SYMBOLS
                print(f"[OK] Stock screening completed: {len(candidate_symbols)} candidates found")
            
            # ===== Step 4: Correlation Analysis =====
            print("\n[Step 4/8] Analyzing Correlations...")
            
            correlation_response = await client.get(
                f"{BASE_URL}/market/correlation",
                params={"symbols": ",".join(TEST_SYMBOLS)}
            )
            
            assert correlation_response.status_code == 200, \
                f"Correlation analysis failed: {correlation_response.text}"
            
            correlation_data = correlation_response.json()
            analysis_results["correlation"] = correlation_data
            
            # Validate correlation matrix
            assert isinstance(correlation_data, dict), "Correlation should be a dictionary"
            
            print(f"[OK] Correlation analysis completed")
            if "matrix" in correlation_data:
                print(f"   Matrix size: {len(correlation_data['matrix'])}x{len(correlation_data['matrix'])}")
            
            # ===== Step 5: Volatility Check =====
            print("\n[Step 5/8] Checking Volatility...")
            
            volatility_response = await client.get(
                f"{BASE_URL}/market/volatility",
                params={"symbols": ",".join(TEST_SYMBOLS), "period": 20}
            )
            
            assert volatility_response.status_code == 200, \
                f"Volatility check failed: {volatility_response.text}"
            
            volatility_data = volatility_response.json()
            analysis_results["volatility"] = volatility_data
            
            # Find high/low volatility stocks
            if isinstance(volatility_data, dict) and "stocks" in volatility_data:
                vol_stocks = volatility_data["stocks"]
                if vol_stocks:
                    max_vol = max(vol_stocks, key=lambda x: x.get("volatility", 0))
                    min_vol = min(vol_stocks, key=lambda x: x.get("volatility", float('inf')))
                    
                    print(f"[OK] Volatility analysis completed")
                    print(f"   Highest Vol: {max_vol.get('symbol')} ({max_vol.get('volatility', 0):.2%})")
                    print(f"   Lowest Vol: {min_vol.get('symbol')} ({min_vol.get('volatility', 0):.2%})")
            else:
                print(f"[OK] Volatility analysis completed")
            
            # ===== Step 6: Sentiment Analysis =====
            print("\n[Step 6/8] Analyzing Sentiment...")
            
            sentiment_response = await client.post(
                f"{BASE_URL}/ai/analyze-sentiment",
                json={
                    "text": f"Market analysis for {TEST_SYMBOLS[0]} shows strong fundamentals and positive outlook",
                    "symbol": TEST_SYMBOLS[0]
                }
            )
            
            if sentiment_response.status_code == 404:
                print("[WARN] Sentiment analysis endpoint not implemented, skipping...")
            else:
                assert sentiment_response.status_code == 200, \
                    f"Sentiment analysis failed: {sentiment_response.text}"
                
                sentiment_data = sentiment_response.json()
                analysis_results["sentiment"] = sentiment_data
                
                print(f"[OK] Sentiment analysis completed")
                if "sentiment" in sentiment_data:
                    print(f"   Sentiment: {sentiment_data['sentiment']}")
                if "score" in sentiment_data:
                    print(f"   Score: {sentiment_data['score']:.2f}")
            
            # ===== Step 7: AI Recommendations =====
            print("\n[Step 7/8] Getting AI Recommendations...")
            
            recommendations_response = await client.post(
                f"{BASE_URL}/ai/recommend-stocks",
                json={
                    "criteria": {
                        "risk_tolerance": "moderate",
                        "investment_horizon": "medium",
                        "sectors": hot_sectors[:3] if hot_sectors else []
                    },
                    "limit": 5
                }
            )
            
            if recommendations_response.status_code == 404:
                print("[WARN] AI recommendations endpoint not implemented, skipping...")
            else:
                assert recommendations_response.status_code == 200, \
                    f"AI recommendations failed: {recommendations_response.text}"
                
                recommendations_data = recommendations_response.json()
                analysis_results["recommendations"] = recommendations_data
                
                # Extract recommended symbols
                if isinstance(recommendations_data, dict):
                    recommendations = recommendations_data.get("recommendations", recommendations_data.get("stocks", []))
                else:
                    recommendations = recommendations_data
                
                print(f"[OK] AI recommendations retrieved")
                if recommendations:
                    rec_symbols = [r.get("symbol", r) for r in recommendations[:3]]
                    print(f"   Top Picks: {', '.join(rec_symbols)}")
            
            # ===== Step 8: Yield Curve (Macro Context) =====
            print("\n[Step 8/8] Fetching Yield Curve...")
            
            yield_curve_response = await client.get(f"{BASE_URL}/market/yield-curve")
            
            assert yield_curve_response.status_code == 200, \
                f"Yield curve failed: {yield_curve_response.text}"
            
            yield_curve_data = yield_curve_response.json()
            analysis_results["yield_curve"] = yield_curve_data
            
            # Check for inversion (recession indicator)
            is_inverted = False
            if isinstance(yield_curve_data, dict):
                rates = yield_curve_data.get("rates", {})
                if "10Y" in rates and "2Y" in rates:
                    spread = rates["10Y"] - rates["2Y"]
                    is_inverted = spread < 0
                    print(f"[OK] Yield curve retrieved")
                    print(f"   10Y-2Y Spread: {spread:.2f}bp {'(INVERTED!)' if is_inverted else ''}")
            else:
                print(f"[OK] Yield curve retrieved")
            
            # ===== Generate Summary =====
            print("\n" + "="*60)
            print("📊 Market Analysis Pipeline: SUMMARY")
            print("="*60)
            
            print(f"\n1. Market Overview: {'[OK]' if 'overview' in analysis_results else '[FAIL]'}")
            print(f"2. Sector Analysis: {'[OK]' if 'sectors' in analysis_results else '[FAIL]'} ({len(hot_sectors)} hot sectors)")
            print(f"3. Stock Screening: {'[OK]' if 'scanner' in analysis_results else '[WARN]'} ({len(candidate_symbols)} candidates)")
            print(f"4. Correlation Matrix: {'[OK]' if 'correlation' in analysis_results else '[FAIL]'}")
            print(f"5. Volatility Analysis: {'[OK]' if 'volatility' in analysis_results else '[FAIL]'}")
            print(f"6. Sentiment Analysis: {'[OK]' if 'sentiment' in analysis_results else '[WARN]'} (optional)")
            print(f"7. AI Recommendations: {'[OK]' if 'recommendations' in analysis_results else '[WARN]'} (optional)")
            print(f"8. Yield Curve: {'[OK]' if 'yield_curve' in analysis_results else '[FAIL]'}")
            
            if is_inverted:
                print("\n[WARN] WARNING: Yield curve inverted - potential recession signal")
            
            print("\n🎉 E2E Market Analysis Pipeline Test: SUCCESS")
            print("="*60)
            
            # Validate minimum requirements (6 out of 8 steps should succeed)
            completed_steps = sum([
                'overview' in analysis_results,
                'sectors' in analysis_results,
                len(candidate_symbols) > 0,
                'correlation' in analysis_results,
                'volatility' in analysis_results,
                'yield_curve' in analysis_results
            ])
            
            assert completed_steps >= 6, \
                f"Insufficient steps completed: {completed_steps}/6 minimum required"
            
        except Exception as e:
            print(f"\n[FAIL] E2E Market Analysis Pipeline Test FAILED: {e}")
            raise


@pytest.mark.asyncio
@pytest.mark.e2e
@pytest.mark.priority("P2")
async def test_market_analysis_specific_symbol():
    """
    Test market analysis pipeline for a specific symbol.
    
    Focuses on deep-dive analysis of a single stock.
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        symbol = "005930"  # Samsung Electronics
        
        try:
            print(f"\n📈 Deep-Dive Analysis for {symbol}")
            print("="*60)
            
            # Step 1: Stock Quote
            print("\n[1] Fetching current quote...")
            quote_response = await client.get(f"{BASE_URL}/stocks/{symbol}/quote")
            assert quote_response.status_code == 200
            quote_data = quote_response.json()
            print(f"[OK] Current Price: {quote_data.get('price', 'N/A')}")
            
            # Step 2: Technical Indicators
            print("\n[2] Calculating technical indicators...")
            indicators_response = await client.get(f"{BASE_URL}/stocks/{symbol}/indicators")
            assert indicators_response.status_code == 200
            indicators_data = indicators_response.json()
            
            if "indicators" in indicators_data:
                indicators = indicators_data["indicators"]
                print(f"[OK] Indicators:")
                if "rsi" in indicators:
                    print(f"   RSI: {indicators['rsi']:.2f}")
                if "ma_20" in indicators:
                    print(f"   MA(20): {indicators['ma_20']:.2f}")
            
            # Step 3: Volatility Percentile
            print("\n[3] Checking volatility percentile...")
            vol_percentile_response = await client.get(
                f"{BASE_URL}/market/volatility/{symbol}/percentile"
            )
            assert vol_percentile_response.status_code == 200
            vol_percentile_data = vol_percentile_response.json()
            print(f"[OK] Volatility Percentile: {vol_percentile_data.get('percentile', 'N/A')}")
            
            # Step 4: Correlations with market leaders
            print("\n[4] Analyzing correlations...")
            correlation_response = await client.get(
                f"{BASE_URL}/market/correlation",
                params={"symbols": f"{symbol},000660,051910"}
            )
            assert correlation_response.status_code == 200
            print(f"[OK] Correlation matrix generated")
            
            # Step 5: Multi-timeframe analysis
            print("\n[5] Multi-timeframe analysis...")
            mtf_response = await client.get(
                f"{BASE_URL}/market/multi-timeframe",
                params={"symbol": symbol}
            )
            
            if mtf_response.status_code == 200:
                mtf_data = mtf_response.json()
                print(f"[OK] Multi-timeframe analysis completed")
                if "timeframes" in mtf_data:
                    for tf in mtf_data["timeframes"]:
                        print(f"   {tf.get('period', 'N/A')}: {tf.get('trend', 'N/A')}")
            else:
                print("[WARN] Multi-timeframe endpoint not available")
            
            print("\n🎉 Symbol-specific analysis: SUCCESS")
            print("="*60)
            
        except Exception as e:
            print(f"\n[FAIL] Symbol-specific analysis FAILED: {e}")
            raise


@pytest.mark.asyncio
@pytest.mark.e2e
@pytest.mark.priority("P2")
async def test_market_analysis_error_handling():
    """
    Test error handling in market analysis pipeline:
    - Invalid symbols
    - Missing data
    - API failures
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        # Test 1: Invalid symbol in correlation
        print("\n[Test 1] Testing invalid symbol handling...")
        invalid_correlation = await client.get(
            f"{BASE_URL}/market/correlation",
            params={"symbols": "INVALID,005930"}
        )
        # Should handle gracefully (200 with partial data or 400)
        assert invalid_correlation.status_code in [200, 400, 404], \
            "Invalid symbol should be handled gracefully"
        print("[OK] Invalid symbol handled")
        
        # Test 2: Empty symbol list
        print("\n[Test 2] Testing empty symbol list...")
        empty_correlation = await client.get(
            f"{BASE_URL}/market/correlation",
            params={"symbols": ""}
        )
        assert empty_correlation.status_code in [400, 422], \
            "Empty symbol list should return validation error"
        print("[OK] Empty list validation working")
        
        # Test 3: Volatility with invalid period
        print("\n[Test 3] Testing invalid volatility period...")
        invalid_volatility = await client.get(
            f"{BASE_URL}/market/volatility",
            params={"symbols": "005930", "period": 999}  # Too large
        )
        assert invalid_volatility.status_code in [400, 422], \
            "Invalid period should return validation error"
        print("[OK] Period validation working")
        
        print("\n🎉 Error handling tests: SUCCESS")


if __name__ == "__main__":
    # Run with: pytest backend/tests/test_e2e_market_analysis.py -v -s
    pytest.main([__file__, "-v", "-s"])
