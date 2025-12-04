# API Documentation

Complete reference for the RAG Search REST API.

## Base URL

```
http://localhost:8000/api/v1
```

## Authentication

Currently uses bearer token placeholder (JWT-ready):

```
Authorization: Bearer <token>
```

## Response Format

All responses follow standard format:

```json
{
  "success": true,
  "data": { /* response payload */ },
  "metadata": {
    "processing_time_ms": 250,
    "tokens_used": 156,
    "model": "qwen2.5:0.5b"
  }
}
```

Error responses:

```json
{
  "success": false,
  "error": "error message",
  "status_code": 400
}
```

## Agents

### List Agents

```http
GET /agents
```

**Query Parameters**:
- `skip` (int, default: 0) - Pagination offset
- `limit` (int, default: 100) - Results per page

**Response**:
```json
{
  "success": true,
  "data": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "name": "Documentation Agent",
      "source_url": "https://example.com/docs",
      "document_count": 42,
      "created_at": "2025-12-07T10:00:00Z"
    }
  ]
}
```

### Get Agent

```http
GET /agents/{agent_id}
```

**Parameters**:
- `agent_id` (UUID) - Agent identifier

**Response**:
```json
{
  "success": true,
  "data": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "name": "Documentation Agent",
    "source_url": "https://example.com/docs",
    "config": {
      "chunk_size": 512,
      "top_k": 5
    },
    "document_count": 42,
    "created_at": "2025-12-07T10:00:00Z"
  }
}
```

### Create Agent

```http
POST /agents
```

**Request Body**:
```json
{
  "name": "Documentation Agent",
  "source_url": "https://example.com/docs",
  "config": {
    "chunk_size": 512,
    "top_k": 5
  }
}
```

**Response** (201 Created):
```json
{
  "success": true,
  "data": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "name": "Documentation Agent",
    "source_url": "https://example.com/docs"
  }
}
```

**Errors**:
- `400` - Invalid request (missing required fields)
- `409` - Agent already exists

### Delete Agent

```http
DELETE /agents/{agent_id}
```

**Response**:
```json
{
  "success": true,
  "data": { "id": "550e8400-e29b-41d4-a716-446655440000" }
}
```

**Errors**:
- `404` - Agent not found
- `500` - Database error

## Chat

### Start Chat

```http
POST /agents/{agent_id}/chat
```

**Parameters**:
- `agent_id` (UUID) - Agent to query

**Request Body**:
```json
{
  "message": "How do I install this?",
  "conversation_id": "660e8400-e29b-41d4-a716-446655440001"
}
```

**Response**:
```json
{
  "success": true,
  "data": {
    "answer": "To install, run: pip install package-name",
    "conversation_id": "660e8400-e29b-41d4-a716-446655440001",
    "confidence": 0.92
  },
  "metadata": {
    "processing_time_ms": 1250,
    "tokens_used": 156,
    "model": "qwen2.5:0.5b"
  }
}
```

**Request Fields**:
- `message` (string, required) - User question/message (1-2000 chars)
- `conversation_id` (UUID, optional) - Continue existing conversation
- `stream` (boolean, optional) - Enable streaming (default: false, not yet implemented)

**Response Fields**:
- `answer` - AI-generated response
- `conversation_id` - ID for follow-up messages
- `confidence` - Score 0.0-1.0 based on retrieval relevance

**Errors**:
- `404` - Agent or conversation not found
- `422` - Invalid request (message too long)
- `500` - LLM service unavailable

### Get Conversation

```http
GET /agents/{agent_id}/conversations/{conversation_id}
```

**Response**:
```json
{
  "success": true,
  "data": {
    "id": "660e8400-e29b-41d4-a716-446655440001",
    "agent_id": "550e8400-e29b-41d4-a716-446655440000",
    "messages": [
      {
        "id": "msg-1",
        "role": "user",
        "content": "How do I install this?",
        "created_at": "2025-12-07T10:00:00Z"
      },
      {
        "id": "msg-2",
        "role": "assistant",
        "content": "To install, run: pip install package-name",
        "created_at": "2025-12-07T10:00:01Z"
      }
    ]
  }
}
```

### List Conversations

```http
GET /agents/{agent_id}/conversations
```

**Query Parameters**:
- `skip` (int, default: 0) - Pagination offset
- `limit` (int, default: 50) - Results per page

**Response**:
```json
{
  "success": true,
  "data": [
    {
      "id": "660e8400-e29b-41d4-a716-446655440001",
      "agent_id": "550e8400-e29b-41d4-a716-446655440000",
      "message_count": 12,
      "created_at": "2025-12-07T10:00:00Z",
      "last_message_at": "2025-12-07T11:30:00Z"
    }
  ]
}
```

## Analytics

### Get Agent Analytics

```http
GET /analytics/agents/{agent_id}
```

**Query Parameters**:
- `start_date` (ISO 8601 datetime) - Filter from date
- `end_date` (ISO 8601 datetime) - Filter to date

**Response**:
```json
{
  "success": true,
  "data": {
    "agent_id": "550e8400-e29b-41d4-a716-446655440000",
    "total_queries": 156,
    "total_conversations": 23,
    "avg_response_time_ms": 1240,
    "avg_confidence": 0.87,
    "top_queries": [
      "How do I install this?",
      "What is the API?"
    ],
    "errors_24h": 2
  }
}
```

### Get System Health

```http
GET /health
```

**Response**:
```json
{
  "success": true,
  "status": "healthy",
  "services": {
    "database": "connected",
    "cache": "connected",
    "ollama": "connected",
    "chromadb": "connected"
  }
}
```

## Errors

### Common Error Responses

| Code | Message | Cause |
|------|---------|-------|
| 400 | Bad Request | Invalid request format |
| 404 | Not Found | Resource doesn't exist |
| 409 | Conflict | Duplicate agent/resource |
| 422 | Unprocessable Entity | Validation error (e.g., message too long) |
| 500 | Internal Server Error | Server error |
| 503 | Service Unavailable | External service down (Ollama, ChromaDB) |

## Rate Limiting

Currently not implemented. Future versions will include:
- Per-agent rate limits
- Per-conversation rate limits
- Burst allowances

## Pagination

Use `skip` and `limit` for pagination:

```http
GET /agents?skip=0&limit=10    # First 10
GET /agents?skip=10&limit=10   # Next 10
```

## Examples

### Python

```python
import requests

BASE_URL = "http://localhost:8000/api/v1"

# Create agent
response = requests.post(
    f"{BASE_URL}/agents",
    json={
        "name": "My Agent",
        "source_url": "https://example.com/docs"
    }
)
agent_id = response.json()["data"]["id"]

# Chat with agent
response = requests.post(
    f"{BASE_URL}/agents/{agent_id}/chat",
    json={"message": "How do I install this?"}
)
print(response.json()["data"]["answer"])
```

### cURL

```bash
# Create agent
curl -X POST http://localhost:8000/api/v1/agents \
  -H "Content-Type: application/json" \
  -d '{
    "name": "My Agent",
    "source_url": "https://example.com/docs"
  }'

# Chat
curl -X POST http://localhost:8000/api/v1/agents/{agent_id}/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "How do I install this?"
  }'
```

### JavaScript

```javascript
const BASE_URL = "http://localhost:8000/api/v1";

// Create agent
const createResponse = await fetch(`${BASE_URL}/agents`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    name: "My Agent",
    source_url: "https://example.com/docs"
  })
});
const agent = await createResponse.json();
const agentId = agent.data.id;

// Chat
const chatResponse = await fetch(
  `${BASE_URL}/agents/${agentId}/chat`,
  {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: "How do I install this?" })
  }
);
const chat = await chatResponse.json();
console.log(chat.data.answer);
```

---

**API Version**: 1.0
**Last Updated**: December 7, 2025
