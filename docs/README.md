# Marketing Multi-Agent System

A sophisticated AI-driven marketing system with multiple specialized agents collaborating to optimize lead management, campaign execution, and customer engagement through adaptive memory and real-time communication.

## System Overview

The Marketing Multi-Agent System consists of three core agents:

1. **Lead Triage Agent** - Categorizes and scores incoming marketing leads
2. **Engagement Agent** - Manages personalized outreach and lead nurturing
3. **Campaign Optimization Agent** - Monitors performance and optimizes campaigns

## Key Features

### 🤖 Intelligent Agents
- **Lead Triage**: ML-powered lead scoring and classification
- **Engagement**: Personalized outreach with sentiment analysis
- **Campaign Optimization**: Performance monitoring and auto-optimization

### 🧠 Adaptive Memory System
- **Short-term Memory**: Conversation context with TTL
- **Long-term Memory**: Customer preferences and history
- **Episodic Memory**: Successful interaction patterns
- **Semantic Memory**: Knowledge graph for domain expertise

### 🔗 Communication Infrastructure
- **JSON-RPC 2.0**: Standardized inter-agent communication
- **WebSocket**: Real-time bidirectional communication
- **HTTP REST**: Traditional API access with OpenAPI docs
- **Agent Handoffs**: Seamless context-preserving transfers

### 📊 Production Features
- Comprehensive logging and monitoring
- Scalable architecture design
- Security-first implementation
- Performance optimization
- Error handling and recovery

## Quick Start

### Prerequisites
- Python 3.9+
- Redis (for memory management)
- Neo4j (for semantic knowledge graph)

### Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd marketing-multi-agent
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Set up environment**
   ```bash
   cp .env.example .env
   # Edit .env with your configuration
   ```

4. **Start external services**
   ```bash
   # Redis
   docker run -d -p 6379:6379 redis:alpine
   
   # Neo4j
   docker run -d -p 7474:7474 -p 7687:7687 \
     -e NEO4J_AUTH=neo4j/password \
     neo4j:latest
   ```

5. **Run the system**
   ```bash
   python main.py
   ```

### Accessing the System

- **HTTP API**: http://localhost:8000
- **WebSocket**: ws://localhost:8001
- **API Docs**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health

## API Usage

### Lead Triage

```python
# Triage a lead
POST /agents/triage/triage_lead
{
  "lead_id": "lead_12345"
}

# Response
{
  "lead_id": "lead_12345",
  "triage_category": "Campaign Qualified",
  "lead_score": 85.5,
  "next_action": "handoff_to_engagement"
}
```

### Engagement

```python
# Start engagement sequence
POST /agents/engagement/engage_lead
{
  "lead_id": "lead_12345"
}

# Response
{
  "lead_id": "lead_12345",
  "engagement_strategy": "high_value_welcome",
  "channel": "email",
  "outreach_result": {...},
  "followup_scheduled": {...}
}
```

### Campaign Optimization

```python
# Optimize campaign
POST /agents/optimizer/optimize_campaign
{
  "campaign_id": "camp_67890"
}

# Response
{
  "campaign_id": "camp_67890",
  "optimization_status": "completed",
  "applied_optimizations": [...],
  "performance_analysis": {...}
}
```

### WebSocket Communication

```javascript
const ws = new WebSocket('ws://localhost:8001');

// Send JSON-RPC request
ws.send(JSON.stringify({
  "jsonrpc": "2.0",
  "method": "triage.triage_lead",
  "params": {"lead_id": "lead_12345"},
  "id": 1
}));

// Handle response
ws.onmessage = (event) => {
  const response = JSON.parse(event.data);
  console.log('Triage result:', response.result);
};
```

## Architecture

### System Architecture
```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│  Lead Triage    │    │   Engagement     │    │   Campaign      │
│     Agent       │    │     Agent        │    │  Optimization   │
│                 │    │                  │    │     Agent       │
└─────────────────┘    └──────────────────┘    └─────────────────┘
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌─────────────────────────┐
                    │    JSON-RPC Handler     │
                    │   (Communication Hub)   │
                    └─────────────────────────┘
                                 │
                  ┌──────────────┴──────────────┐
                  │                             │
         ┌─────────────────┐           ┌─────────────────┐
         │  WebSocket      │           │   HTTP REST     │
         │   Transport     │           │   Transport     │
         └─────────────────┘           └─────────────────┘
                                 │
                    ┌─────────────────────────┐
                    │    Memory Manager       │
                    │  (Redis + Neo4j)        │
                    └─────────────────────────┘
                                 │
                    ┌─────────────────────────┐
                    │     MCP Server          │
                    │   (Data Access)         │
                    └─────────────────────────┘
```

### Agent Communication Flow
```
Lead Triage → Engagement → Campaign Optimization → Manager (if escalation)
     ↑             ↑              ↑                        ↑
     └─────────────┴──────────────┴────── Handoff ────────┘
                          Manager
```

## Configuration

### Environment Variables

```bash
# Database Configuration
DATABASE_URL=sqlite:///./marketing_system.db
REDIS_URL=redis://localhost:6379
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password

# Server Configuration
HOST=localhost
PORT=8000
WEBSOCKET_PORT=8001

# Security
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256

# Memory Configuration
SHORT_TERM_MEMORY_TTL=3600
LONG_TERM_MEMORY_TTL=2592000
EPISODIC_MEMORY_MAX_SIZE=1000

# Dataset
DATASET_PATH=./dataset
```

## Development

### Project Structure
```
marketing-multi-agent/
├── src/
│   ├── agents/              # Agent implementations
│   ├── communication/       # JSON-RPC handlers
│   ├── transport/          # WebSocket & HTTP servers
│   ├── memory/             # Memory management
│   ├── orchestration/      # Agent handoff logic
│   ├── mcp/               # Model Context Protocol
│   └── models/            # Data models
├── dataset/               # Synthetic marketing data
├── docs/                 # Documentation
├── tests/               # Test suite
├── main.py             # Application entry point
└── requirements.txt    # Dependencies
```

### Running Tests
```bash
pytest tests/
```

### Code Quality
```bash
# Linting
flake8 src/

# Type checking
mypy src/

# Format code
black src/
```

## Monitoring & Observability

### Health Endpoints
- `GET /health` - Basic health check
- `GET /health/detailed` - Detailed system status
- `GET /system/stats` - Performance statistics

### Logging
- Structured logging with timestamps
- Request/response tracking
- Agent action audit trail
- Performance metrics collection

### Metrics
- Request latency and throughput
- Agent performance metrics
- Memory usage statistics
- Handoff success rates

## Security Considerations

### Authentication & Authorization
- JWT token-based authentication
- Role-based access control
- API rate limiting
- Input validation and sanitization

### Data Protection
- Sensitive data encryption
- Secure communication channels
- GDPR compliance features
- Audit logging

### Production Hardening
- Security headers implementation
- CORS configuration
- Input size limits
- Error message sanitization

## Deployment

### Docker Deployment
```bash
# Build image
docker build -t marketing-multi-agent .

# Run with docker-compose
docker-compose up -d
```

### Kubernetes Deployment
```bash
# Apply configurations
kubectl apply -f k8s/

# Check deployment status
kubectl get pods -l app=marketing-multi-agent
```

### Production Checklist
- [ ] Environment variables configured
- [ ] External services (Redis, Neo4j) running
- [ ] Security settings enabled
- [ ] Monitoring and logging configured
- [ ] Backup and recovery procedures
- [ ] Load balancing configured
- [ ] SSL/TLS certificates installed

## Troubleshooting

### Common Issues

**Connection Errors**
```bash
# Check Redis connection
redis-cli ping

# Check Neo4j connection
curl http://localhost:7474/
```

**Memory Issues**
```bash
# Clear Redis cache
redis-cli FLUSHALL

# Restart Neo4j
docker restart neo4j-container
```

**Performance Issues**
- Monitor `/system/stats` endpoint
- Check agent processing times
- Review memory usage patterns
- Optimize database queries

## Contributing

1. Fork the repository
2. Create a feature branch
3. Implement changes with tests
4. Run quality checks
5. Submit a pull request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For support and questions:
- Create an issue in the repository
- Review the documentation in `/docs`
- Check the API documentation at `/docs`