from pydantic import BaseSettings
from typing import Optional
import os

class Settings(BaseSettings):
    # Database Configuration
    DATABASE_URL: str = "sqlite:///./marketing_system.db"
    REDIS_URL: str = "redis://localhost:6379"
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "password"
    
    # Server Configuration
    HOST: str = "localhost"
    PORT: int = 8000
    WEBSOCKET_PORT: int = 8001
    
    # Security
    SECRET_KEY: str = "your-secret-key-here"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # Agent Configuration
    LEAD_TRIAGE_AGENT_ID: str = "lead-triage-001"
    ENGAGEMENT_AGENT_ID: str = "engagement-001"
    CAMPAIGN_OPTIMIZER_AGENT_ID: str = "campaign-optimizer-001"
    
    # Memory Configuration
    SHORT_TERM_MEMORY_TTL: int = 3600  # 1 hour
    LONG_TERM_MEMORY_TTL: int = 86400 * 30  # 30 days
    EPISODIC_MEMORY_MAX_SIZE: int = 1000
    
    # MCP Configuration
    MCP_SERVER_HOST: str = "localhost"
    MCP_SERVER_PORT: int = 9000
    
    # Dataset paths
    DATASET_PATH: str = "./dataset"
    
    class Config:
        env_file = ".env"

settings = Settings()