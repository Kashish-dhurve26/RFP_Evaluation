# config template for ACU pipeline
# Copy this to config.py and fill in your own credentials
# DO NOT commit config.py to version control

# -- azure content understanding --
ACU_ENDPOINT = "https://your-acu-service.services.ai.azure.com"
ACU_API_KEY = "your-acu-api-key"

# -- openai stuff --
AZURE_OPENAI_ENDPOINT = "https://your-openai-service.openai.azure.com/"
AZURE_OPENAI_API_KEY = "your-openai-api-key"
AZURE_OPENAI_API_VERSION = "2023-07-01-preview"
EMBEDDING_DEPLOYMENT = "text-embedding-3-large"
EMBEDDING_DIMENSIONS = 3072
LLM_DEPLOYMENT = "gpt-4o"

# -- search index --
SEARCH_ENDPOINT = "https://your-search-service.search.windows.net"
SEARCH_API_KEY = "your-search-api-key"
SEARCH_INDEX_NAME = "supplier-docs-index"

VECTOR_STORE_TYPE = "azure_ai_search"

# alt vector dbs (not used rn)
QDRANT_HOST = "localhost"
QDRANT_PORT = 6333
QDRANT_URL = None
QDRANT_API_KEY = None

OPENSEARCH_HOST = "localhost"
OPENSEARCH_PORT = 9200
OPENSEARCH_USERNAME = None
OPENSEARCH_PASSWORD = None
OPENSEARCH_USE_SSL = False

# tweak these for perf
CHUNK_SIZE = 2000
CHUNK_OVERLAP = 200
TOP_K_RESULTS = 5
EMBEDDING_BATCH_SIZE = 16
