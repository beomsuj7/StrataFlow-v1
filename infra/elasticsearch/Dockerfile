FROM docker.elastic.co/elasticsearch/elasticsearch:8.11.0

# Install Korean Nori analysis plugin for morphological tokenization
RUN bin/elasticsearch-plugin install --batch analysis-nori
