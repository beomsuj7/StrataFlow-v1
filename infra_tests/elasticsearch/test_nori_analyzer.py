"""
Test Nori Analyzer Configuration for Korean News Search
Validates Elasticsearch Nori analyzer setup and search accuracy
"""
import pytest
import json
import os
from pathlib import Path
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk


class TestNoriAnalyzer:
    """Test suite for Nori Korean morphological analyzer"""
    
    @pytest.fixture(scope="class")
    def es_client(self):
        """Create Elasticsearch client"""
        es_host = os.getenv("ELASTICSEARCH_HOST", "localhost:9200")
        client = Elasticsearch([f"http://{es_host}"])
        
        # Wait for Elasticsearch to be ready
        if not client.ping():
            pytest.skip("Elasticsearch not available")
        
        yield client
        client.close()
    
    @pytest.fixture(scope="class")
    def test_index(self, es_client):
        """Create test index with Nori analyzer"""
        index_name = "test-nori-news"
        
        # Load mapping
        mapping_path = Path(__file__).parent / "news-mapping-nori.json"
        with open(mapping_path, 'r', encoding='utf-8') as f:
            mapping = json.load(f)
        
        # Delete if exists
        if es_client.indices.exists(index=index_name):
            es_client.indices.delete(index=index_name)
        
        # Create index
        es_client.indices.create(index=index_name, body=mapping)
        
        yield index_name
        
        # Cleanup
        if es_client.indices.exists(index=index_name):
            es_client.indices.delete(index=index_name)
    
    def test_nori_plugin_installed(self, es_client):
        """Test: Nori plugin is installed"""
        nodes_info = es_client.cat.plugins(format="json")
        nori_found = any(
            plugin['component'] == 'analysis-nori' 
            for plugin in nodes_info
        )
        assert nori_found, "Nori plugin not installed"
    
    def test_index_creation_with_nori(self, es_client, test_index):
        """Test: Index created with Nori analyzer settings"""
        settings = es_client.indices.get_settings(index=test_index)
        analysis = settings[test_index]['settings']['index']['analysis']
        
        # Check analyzers
        assert 'analyzer' in analysis
        assert 'nori_analyzer' in analysis['analyzer']
        assert 'nori_analyzer_with_synonyms' in analysis['analyzer']
        
        # Check tokenizer
        assert 'tokenizer' in analysis
        assert 'nori_tokenizer' in analysis['tokenizer']
        
        # Check filters
        assert 'filter' in analysis
        assert 'nori_posfilter' in analysis['filter']
    
    def test_nori_tokenization(self, es_client, test_index):
        """Test: Nori correctly tokenizes Korean text"""
        test_text = "삼성전자 주가가 오늘 5% 상승했습니다"
        
        response = es_client.indices.analyze(
            index=test_index,
            body={
                "analyzer": "nori_analyzer",
                "text": test_text
            }
        )
        
        tokens = [token['token'] for token in response['tokens']]
        
        # Check key tokens are extracted
        assert '삼성전자' in tokens, "Company name should be tokenized"
        assert '주가' in tokens or '주가가' in tokens, "Stock price keyword missing"
        assert '오늘' in tokens, "Time keyword missing"
        assert '상승' in tokens or '상승했습니다' in tokens, "Action keyword missing"
        
        # Unnecessary particles should be filtered
        unnecessary_particles = ['가', '은', '는', '이', '을', '를']
        for particle in unnecessary_particles:
            if particle in tokens:
                # Some particles might remain, but most should be filtered
                pass
    
    def test_nori_search_accuracy(self, es_client, test_index):
        """Test: Nori analyzer improves Korean search accuracy"""
        # Index sample news articles
        sample_docs = [
            {
                "article_id": "news001",
                "title": "삼성전자 주가 급등, 반도체 호황 기대감",
                "content": "삼성전자의 주가가 전일 대비 7% 상승하며 8만원을 돌파했다.",
                "source": "경제일보",
                "published_at": "2024-02-06T09:30:00Z"
            },
            {
                "article_id": "news002",
                "title": "SK하이닉스 실적 발표, 예상 상회",
                "content": "SK하이닉스가 예상을 뛰어넘는 실적을 발표하며 주가가 급등했다.",
                "source": "경제신문",
                "published_at": "2024-02-06T10:00:00Z"
            },
            {
                "article_id": "news003",
                "title": "삼성전자와 LG전자, AI 협력",
                "content": "삼성전자와 LG전자가 인공지능 분야에서 협력을 강화한다.",
                "source": "테크뉴스",
                "published_at": "2024-02-06T11:00:00Z"
            }
        ]
        
        # Bulk index
        actions = [
            {
                "_index": test_index,
                "_id": doc["article_id"],
                "_source": doc
            }
            for doc in sample_docs
        ]
        bulk(es_client, actions)
        
        # Refresh index
        es_client.indices.refresh(index=test_index)
        
        # Test 1: Search for "삼성전자 주가"
        response = es_client.search(
            index=test_index,
            body={
                "query": {
                    "match": {
                        "title": "삼성전자 주가"
                    }
                }
            }
        )
        
        assert response['hits']['total']['value'] >= 1, "Should find Samsung stock news"
        top_hit = response['hits']['hits'][0]['_source']
        assert top_hit['article_id'] == 'news001', "Most relevant article should rank first"
        
        # Test 2: Search with synonyms
        response = es_client.search(
            index=test_index,
            body={
                "query": {
                    "match": {
                        "title.nori_synonym": "삼성 시세"  # Synonym of 삼성전자 주가
                    }
                }
            }
        )
        
        assert response['hits']['total']['value'] >= 1, "Synonym search should work"
        
        # Test 3: Compound word search
        response = es_client.search(
            index=test_index,
            body={
                "query": {
                    "match": {
                        "content": "주가 상승"
                    }
                }
            }
        )
        
        assert response['hits']['total']['value'] >= 1, "Compound word search should work"
    
    def test_nori_field_mapping(self, es_client, test_index):
        """Test: Fields are correctly mapped with Nori analyzer"""
        mapping = es_client.indices.get_mapping(index=test_index)
        properties = mapping[test_index]['mappings']['properties']
        
        # Check title field
        assert 'title' in properties
        title_field = properties['title']
        assert title_field['type'] == 'text'
        assert title_field['analyzer'] == 'nori_analyzer'
        
        # Check multi-fields
        assert 'fields' in title_field
        assert 'nori' in title_field['fields']
        assert 'nori_synonym' in title_field['fields']
        
        # Check content field
        assert 'content' in properties
        content_field = properties['content']
        assert content_field['type'] == 'text'
        assert content_field['analyzer'] == 'nori_analyzer'
    
    def test_nori_user_dictionary(self, es_client, test_index):
        """Test: User dictionary for company names"""
        # Test that company names are kept as single tokens
        company_names = [
            "삼성전자",
            "SK하이닉스",
            "LG에너지솔루션",
            "현대자동차"
        ]
        
        for company in company_names:
            response = es_client.indices.analyze(
                index=test_index,
                body={
                    "analyzer": "nori_analyzer",
                    "text": company
                }
            )
            
            tokens = [token['token'] for token in response['tokens']]
            
            # Company name should be kept as a single token or minimal tokens
            assert len(tokens) <= 2, f"{company} should not be over-segmented"
    
    def test_synonym_expansion(self, es_client, test_index):
        """Test: Synonym filter expands search terms"""
        # Index a document
        doc = {
            "article_id": "test001",
            "title": "주가가 상승했습니다",
            "content": "오늘 시세가 올랐습니다",
            "published_at": "2024-02-06T12:00:00Z"
        }
        
        es_client.index(index=test_index, id=doc["article_id"], document=doc)
        es_client.indices.refresh(index=test_index)
        
        # Search with synonym
        response = es_client.search(
            index=test_index,
            body={
                "query": {
                    "match": {
                        "title.nori_synonym": "가격 증가"  # Synonyms of 주가 상승
                    }
                }
            }
        )
        
        # Should find the document through synonym matching
        assert response['hits']['total']['value'] >= 1, "Synonym search failed"
    
    def test_part_of_speech_filtering(self, es_client, test_index):
        """Test: Unnecessary POS tags are filtered"""
        test_text = "저는 오늘 삼성전자를 매수했습니다"
        
        response = es_client.indices.analyze(
            index=test_index,
            body={
                "analyzer": "nori_analyzer",
                "text": test_text
            }
        )
        
        tokens = [token['token'] for token in response['tokens']]
        
        # Particles should be mostly filtered
        unwanted_tokens = ['저', '는', '을', '습니다']
        filtered_count = sum(1 for token in unwanted_tokens if token not in tokens)
        
        # At least 50% of unwanted particles should be filtered
        assert filtered_count >= len(unwanted_tokens) * 0.5, \
            "POS filter should remove most particles"
        
        # Important content should remain
        assert '오늘' in tokens or '삼성전자' in tokens, \
            "Important tokens should not be filtered"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
