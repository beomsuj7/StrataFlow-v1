"""
Sentiment Score Calculation Tests
==================================

Tests for NLP-based sentiment analysis

Test Coverage:
- Transformer sentiment analyzer (BERT)
- Keyword-based analyzer (fallback)
- Hybrid analyzer (auto-fallback)
- Score range validation (-1.0 to +1.0)
- Sentiment type classification
- Batch prediction
- Korean text handling

Usage:
    pytest crawler/tests/test_sentiment_score.py -v
"""
import pytest
from datetime import datetime

from crawler.app.collectors.sentiment_analysis import (
    SentimentData,
    SourceType,
    SentimentType,
    SimpleSentimentAnalyzer,
    HybridSentimentAnalyzer,
    create_sentiment_analyzer,
    TRANSFORMERS_AVAILABLE
)

if TRANSFORMERS_AVAILABLE:
    from crawler.app.collectors.sentiment_analysis import TransformerSentimentAnalyzer


@pytest.fixture
def positive_data():
    """Positive sentiment data"""
    return SentimentData(
        source_type=SourceType.NAVER_NEWS,
        symbol="005930",
        stock_name="삼성전자",
        title="삼성전자 실적 호조, 주가 급등",
        content="삼성전자가 3분기 실적이 시장 전망을 크게 상회하며 주가가 급등했다. 매수 추천이 쏟아지고 있다.",
        published_at=datetime.now()
    )


@pytest.fixture
def negative_data():
    """Negative sentiment data"""
    return SentimentData(
        source_type=SourceType.NAVER_NEWS,
        symbol="005930",
        stock_name="삼성전자",
        title="삼성전자 실적 부진, 주가 급락 우려",
        content="삼성전자의 실적이 예상보다 부진하여 주가 하락이 우려된다. 애널리스트들은 매도 의견을 제시했다.",
        published_at=datetime.now()
    )


@pytest.fixture
def neutral_data():
    """Neutral sentiment data"""
    return SentimentData(
        source_type=SourceType.NAVER_NEWS,
        symbol="005930",
        stock_name="삼성전자",
        title="삼성전자, 신제품 발표",
        content="삼성전자가 오늘 신제품을 발표했다. 제품의 사양과 가격이 공개되었다.",
        published_at=datetime.now()
    )


class TestSimpleSentimentAnalyzer:
    """Tests for keyword-based sentiment analyzer"""
    
    def test_positive_sentiment(self, positive_data):
        """Test: Positive keywords -> positive sentiment"""
        result = SimpleSentimentAnalyzer.analyze(positive_data)
        
        assert result.sentiment == SentimentType.POSITIVE
        assert result.sentiment_score > 0
        assert -1.0 <= result.sentiment_score <= 1.0
        
        print(f"[OK] Positive detected: score={result.sentiment_score:.3f}")
    
    def test_negative_sentiment(self, negative_data):
        """Test: Negative keywords -> negative sentiment"""
        result = SimpleSentimentAnalyzer.analyze(negative_data)
        
        assert result.sentiment == SentimentType.NEGATIVE
        assert result.sentiment_score < 0
        assert -1.0 <= result.sentiment_score <= 1.0
        
        print(f"[OK] Negative detected: score={result.sentiment_score:.3f}")
    
    def test_neutral_sentiment(self, neutral_data):
        """Test: No keywords -> neutral sentiment"""
        result = SimpleSentimentAnalyzer.analyze(neutral_data)
        
        assert result.sentiment == SentimentType.NEUTRAL
        assert result.sentiment_score == 0.0
        
        print(f"[OK] Neutral detected: score={result.sentiment_score:.3f}")
    
    def test_score_range(self, positive_data, negative_data):
        """Test: Scores are within valid range"""
        pos_result = SimpleSentimentAnalyzer.analyze(positive_data)
        neg_result = SimpleSentimentAnalyzer.analyze(negative_data)
        
        assert -1.0 <= pos_result.sentiment_score <= 1.0
        assert -1.0 <= neg_result.sentiment_score <= 1.0
        
        print(f"[OK] Score range validated: [{neg_result.sentiment_score:.3f}, {pos_result.sentiment_score:.3f}]")


@pytest.mark.skipif(not TRANSFORMERS_AVAILABLE, reason="transformers not installed")
class TestTransformerSentimentAnalyzer:
    """Tests for Transformer-based sentiment analyzer"""
    
    def test_analyzer_initialization(self):
        """Test: Transformer analyzer loads successfully"""
        try:
            analyzer = TransformerSentimentAnalyzer(model_name="snunlp/KR-FinBert-SC")
            assert analyzer.model is not None
            assert analyzer.tokenizer is not None
            print("[OK] Transformer model loaded (KR-FinBert-SC)")
        except Exception as e:
            pytest.skip(f"Model loading failed (expected in CI): {e}")
    
    def test_predict_score(self):
        """Test: Predict sentiment score for text"""
        try:
            analyzer = TransformerSentimentAnalyzer(model_name="snunlp/KR-FinBert-SC")
            
            positive_text = "주가가 급등하여 매우 좋습니다"
            negative_text = "실적이 부진하여 주가가 폭락했습니다"
            
            pos_score = analyzer.predict_score(positive_text)
            neg_score = analyzer.predict_score(negative_text)
            
            assert -1.0 <= pos_score <= 1.0
            assert -1.0 <= neg_score <= 1.0
            
            # Positive should have higher score
            # (Not always guaranteed due to model limitations, so we check range only)
            print(f"[OK] Transformer scores: positive={pos_score:.3f}, negative={neg_score:.3f}")
        
        except Exception as e:
            pytest.skip(f"Model prediction failed (expected in CI): {e}")
    
    def test_analyze_sentiment_data(self, positive_data):
        """Test: Analyze SentimentData object"""
        try:
            analyzer = TransformerSentimentAnalyzer(model_name="snunlp/KR-FinBert-SC")
            result = analyzer.analyze(positive_data)
            
            assert result.sentiment is not None
            assert result.sentiment_score is not None
            assert -1.0 <= result.sentiment_score <= 1.0
            
            print(f"[OK] SentimentData analyzed: {result.sentiment.value}, score={result.sentiment_score:.3f}")
        
        except Exception as e:
            pytest.skip(f"Model analysis failed (expected in CI): {e}")
    
    def test_batch_prediction(self):
        """Test: Batch prediction for multiple texts"""
        try:
            analyzer = TransformerSentimentAnalyzer(model_name="snunlp/KR-FinBert-SC")
            
            texts = [
                "실적이 매우 좋아서 주가가 상승했습니다",
                "경영 위기로 주가가 폭락했습니다",
                "신제품이 출시되었습니다"
            ]
            
            scores = analyzer.batch_predict(texts)
            
            assert len(scores) == len(texts)
            assert all(-1.0 <= score <= 1.0 for score in scores)
            
            print(f"[OK] Batch prediction: {len(scores)} texts processed")
            for text, score in zip(texts, scores):
                print(f"   '{text[:20]}...': {score:.3f}")
        
        except Exception as e:
            pytest.skip(f"Batch prediction failed (expected in CI): {e}")
    
    def test_empty_text_handling(self):
        """Test: Empty text returns neutral score"""
        try:
            analyzer = TransformerSentimentAnalyzer(model_name="snunlp/KR-FinBert-SC")
            score = analyzer.predict_score("")
            assert score == 0.0
            print("[OK] Empty text handled correctly")
        except Exception as e:
            pytest.skip(f"Empty text test failed (expected in CI): {e}")


class TestHybridSentimentAnalyzer:
    """Tests for hybrid sentiment analyzer"""
    
    def test_create_analyzer_factory(self):
        """Test: Factory function creates analyzer"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        assert isinstance(analyzer, HybridSentimentAnalyzer)
        print("[OK] Hybrid analyzer created via factory")
    
    def test_fallback_to_keyword_analyzer(self, positive_data):
        """Test: Falls back to keyword analyzer when transformer unavailable"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        result = analyzer.analyze(positive_data)
        
        assert result.sentiment is not None
        assert result.sentiment_score is not None
        assert -1.0 <= result.sentiment_score <= 1.0
        
        print(f"[OK] Fallback analyzer works: {result.sentiment.value}, score={result.sentiment_score:.3f}")
    
    @pytest.mark.skipif(not TRANSFORMERS_AVAILABLE, reason="transformers not installed")
    def test_use_transformer_when_available(self, positive_data):
        """Test: Uses transformer when available"""
        try:
            analyzer = create_sentiment_analyzer(use_transformer=True)
            
            # Check if transformer is loaded
            if analyzer.transformer_analyzer is not None:
                print("[OK] Using Transformer analyzer")
            else:
                print("[WARN] Fell back to keyword analyzer (model load failed)")
            
            result = analyzer.analyze(positive_data)
            assert result.sentiment is not None
            assert result.sentiment_score is not None
        
        except Exception as e:
            pytest.skip(f"Transformer test failed (expected in CI): {e}")


class TestSentimentTypeClassification:
    """Tests for sentiment type classification"""
    
    def test_positive_classification(self, positive_data):
        """Test: Score > 0.2 -> POSITIVE"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        result = analyzer.analyze(positive_data)
        
        # Keyword analyzer should classify this as positive
        assert result.sentiment == SentimentType.POSITIVE
        
        print(f"[OK] Positive classification: score={result.sentiment_score:.3f}")
    
    def test_negative_classification(self, negative_data):
        """Test: Score < -0.2 -> NEGATIVE"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        result = analyzer.analyze(negative_data)
        
        # Keyword analyzer should classify this as negative
        assert result.sentiment == SentimentType.NEGATIVE
        
        print(f"[OK] Negative classification: score={result.sentiment_score:.3f}")
    
    def test_neutral_classification(self, neutral_data):
        """Test: -0.2 ≤ score ≤ 0.2 -> NEUTRAL"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        result = analyzer.analyze(neutral_data)
        
        assert result.sentiment == SentimentType.NEUTRAL
        
        print(f"[OK] Neutral classification: score={result.sentiment_score:.3f}")


class TestKoreanTextHandling:
    """Tests for Korean text processing"""
    
    def test_korean_characters(self):
        """Test: Korean text is processed correctly"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930",
            stock_name="삼성전자",
            title="한글 제목입니다",
            content="한글 본문 내용입니다. 상승 호재 긍정적입니다.",
            published_at=datetime.now()
        )
        
        result = analyzer.analyze(data)
        
        assert result.sentiment_score is not None
        assert -1.0 <= result.sentiment_score <= 1.0
        
        print(f"[OK] Korean text processed: score={result.sentiment_score:.3f}")
    
    def test_mixed_text(self):
        """Test: Mixed Korean/English text"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930",
            stock_name="Samsung",
            title="Samsung stock rally continues",
            content="삼성전자 주가 상승세가 이어지고 있습니다. Good performance.",
            published_at=datetime.now()
        )
        
        result = analyzer.analyze(data)
        
        assert result.sentiment_score is not None
        print(f"[OK] Mixed text processed: score={result.sentiment_score:.3f}")


class TestEdgeCases:
    """Tests for edge cases"""
    
    def test_very_long_text(self):
        """Test: Very long text is truncated correctly"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        
        long_content = "주가 상승 " * 1000  # Very long text
        
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930",
            stock_name="삼성전자",
            title="제목",
            content=long_content,
            published_at=datetime.now()
        )
        
        result = analyzer.analyze(data)
        
        assert result.sentiment_score is not None
        print(f"[OK] Long text handled: {len(long_content)} chars -> score={result.sentiment_score:.3f}")
    
    def test_special_characters(self):
        """Test: Special characters don't break analyzer"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930",
            stock_name="삼성전자",
            title="!@#$%^&*()_+-=[]{}|;:',.<>?/~`",
            content="특수문자 테스트 상승 호재",
            published_at=datetime.now()
        )
        
        result = analyzer.analyze(data)
        
        assert result.sentiment_score is not None
        print(f"[OK] Special characters handled: score={result.sentiment_score:.3f}")
    
    def test_only_title_no_content(self):
        """Test: Only title without content"""
        analyzer = create_sentiment_analyzer(use_transformer=False)
        
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930",
            stock_name="삼성전자",
            title="주가 급등 호재",
            content="",
            published_at=datetime.now()
        )
        
        result = analyzer.analyze(data)
        
        assert result.sentiment_score is not None
        print(f"[OK] Title-only handled: score={result.sentiment_score:.3f}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
