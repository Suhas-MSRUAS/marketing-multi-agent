from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
import asyncio
import json
import time
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
import logging

from ..communication.jsonrpc_handler import JSONRPCHandler, JSONRPCBatchHandler
from ..config import settings

logger = logging.getLogger(__name__)

# Global instances
jsonrpc_handler = JSONRPCHandler()
batch_handler = JSONRPCBatchHandler(jsonrpc_handler)

# Request tracking
request_stats = {
    "total_requests": 0,
    "total_bytes_in": 0,
    "total_bytes_out": 0,
    "average_response_time": 0.0,
    "active_requests": 0
}

app = FastAPI(
    title="Marketing Multi-Agent System API",
    description="HTTP transport layer for the Marketing Multi-Agent System",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Log all HTTP requests and responses"""
    start_time = time.time()
    request_id = str(uuid.uuid4())
    
    # Update stats
    request_stats["active_requests"] += 1
    request_stats["total_requests"] += 1
    
    # Get request body size
    body = await request.body()
    request_stats["total_bytes_in"] += len(body)
    
    # Process request
    response = await call_next(request)
    
    # Calculate response time
    process_time = time.time() - start_time
    
    # Update average response time
    current_avg = request_stats["average_response_time"]
    total_requests = request_stats["total_requests"]
    request_stats["average_response_time"] = (current_avg * (total_requests - 1) + process_time) / total_requests
    
    # Log request
    log_entry = {
        "request_id": request_id,
        "method": request.method,
        "url": str(request.url),
        "status_code": response.status_code,
        "process_time": process_time,
        "bytes_in": len(body),
        "timestamp": datetime.utcnow().isoformat()
    }
    
    logger.info(f"HTTP request: {log_entry}")
    
    # Add custom headers
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time"] = str(process_time)
    
    request_stats["active_requests"] -= 1
    
    return response

# Health check endpoints
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
        "services": {
            "jsonrpc_handler": "active",
            "agents": "active",
            "memory": "active",
            "transport": "active"
        }
    }

@app.get("/health/detailed")
async def detailed_health_check():
    """Detailed health check with metrics"""
    # Get agent statuses
    agent_response = await jsonrpc_handler.handle_request(json.dumps({
        "jsonrpc": "2.0",
        "method": "system.agent_status",
        "id": 1
    }))
    
    agent_statuses = json.loads(agent_response).get("result", {})
    
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
        "request_stats": request_stats,
        "agents": agent_statuses,
        "uptime_seconds": time.time() - start_time if 'start_time' in globals() else 0
    }

# JSON-RPC endpoints
@app.post("/jsonrpc")
async def jsonrpc_endpoint(request: Request, background_tasks: BackgroundTasks):
    """Single JSON-RPC request endpoint"""
    try:
        # Get request body
        body = await request.body()
        request_data = body.decode('utf-8')
        
        # Validate content type
        content_type = request.headers.get("content-type", "")
        if "application/json" not in content_type:
            raise HTTPException(
                status_code=400,
                detail="Content-Type must be application/json"
            )
        
        # Process request
        response_data = await jsonrpc_handler.handle_request(request_data)
        
        # Update output stats
        request_stats["total_bytes_out"] += len(response_data.encode('utf-8'))
        
        # Schedule background task for cleanup/logging
        background_tasks.add_task(log_jsonrpc_call, request_data, response_data)
        
        # Return JSON response
        return JSONResponse(
            content=json.loads(response_data),
            media_type="application/json"
        )
        
    except json.JSONDecodeError:
        error_response = {
            "jsonrpc": "2.0",
            "error": {
                "code": -32700,
                "message": "Parse error"
            },
            "id": None
        }
        return JSONResponse(content=error_response, status_code=400)
    
    except Exception as e:
        logger.error(f"JSON-RPC endpoint error: {e}")
        error_response = {
            "jsonrpc": "2.0",
            "error": {
                "code": -32603,
                "message": "Internal error"
            },
            "id": None
        }
        return JSONResponse(content=error_response, status_code=500)

@app.post("/jsonrpc/batch")
async def jsonrpc_batch_endpoint(request: Request, background_tasks: BackgroundTasks):
    """Batch JSON-RPC request endpoint"""
    try:
        # Get request body
        body = await request.body()
        request_data = body.decode('utf-8')
        
        # Validate content type
        content_type = request.headers.get("content-type", "")
        if "application/json" not in content_type:
            raise HTTPException(
                status_code=400,
                detail="Content-Type must be application/json"
            )
        
        # Process batch request
        response_data = await batch_handler.handle_batch_request(request_data)
        
        # Update output stats
        request_stats["total_bytes_out"] += len(response_data.encode('utf-8'))
        
        # Schedule background task
        background_tasks.add_task(log_jsonrpc_batch_call, request_data, response_data)
        
        # Return JSON response
        return JSONResponse(
            content=json.loads(response_data),
            media_type="application/json"
        )
        
    except json.JSONDecodeError:
        error_response = {
            "jsonrpc": "2.0",
            "error": {
                "code": -32700,
                "message": "Parse error - Invalid batch format"
            },
            "id": None
        }
        return JSONResponse(content=error_response, status_code=400)
    
    except Exception as e:
        logger.error(f"JSON-RPC batch endpoint error: {e}")
        error_response = {
            "jsonrpc": "2.0",
            "error": {
                "code": -32603,
                "message": "Internal error"
            },
            "id": None
        }
        return JSONResponse(content=error_response, status_code=500)

# Agent-specific endpoints for convenience
@app.post("/agents/triage/{method}")
async def triage_agent_endpoint(method: str, request: Request):
    """Direct endpoint for Lead Triage Agent"""
    body = await request.body()
    params = json.loads(body.decode('utf-8')) if body else {}
    
    jsonrpc_request = {
        "jsonrpc": "2.0",
        "method": f"triage.{method}",
        "params": params,
        "id": 1
    }
    
    response = await jsonrpc_handler.handle_request(json.dumps(jsonrpc_request))
    response_data = json.loads(response)
    
    if "error" in response_data:
        return JSONResponse(content=response_data["error"], status_code=400)
    
    return JSONResponse(content=response_data["result"])

@app.post("/agents/engagement/{method}")
async def engagement_agent_endpoint(method: str, request: Request):
    """Direct endpoint for Engagement Agent"""
    body = await request.body()
    params = json.loads(body.decode('utf-8')) if body else {}
    
    jsonrpc_request = {
        "jsonrpc": "2.0",
        "method": f"engagement.{method}",
        "params": params,
        "id": 1
    }
    
    response = await jsonrpc_handler.handle_request(json.dumps(jsonrpc_request))
    response_data = json.loads(response)
    
    if "error" in response_data:
        return JSONResponse(content=response_data["error"], status_code=400)
    
    return JSONResponse(content=response_data["result"])

@app.post("/agents/optimizer/{method}")
async def optimizer_agent_endpoint(method: str, request: Request):
    """Direct endpoint for Campaign Optimizer Agent"""
    body = await request.body()
    params = json.loads(body.decode('utf-8')) if body else {}
    
    jsonrpc_request = {
        "jsonrpc": "2.0",
        "method": f"optimizer.{method}",
        "params": params,
        "id": 1
    }
    
    response = await jsonrpc_handler.handle_request(json.dumps(jsonrpc_request))
    response_data = json.loads(response)
    
    if "error" in response_data:
        return JSONResponse(content=response_data["error"], status_code=400)
    
    return JSONResponse(content=response_data["result"])

# System endpoints
@app.get("/system/stats")
async def system_stats():
    """Get system statistics"""
    return {
        "request_stats": request_stats,
        "timestamp": datetime.utcnow().isoformat()
    }

@app.post("/system/handoff")
async def system_handoff(request: Request):
    """Initiate agent handoff"""
    body = await request.body()
    params = json.loads(body.decode('utf-8')) if body else {}
    
    jsonrpc_request = {
        "jsonrpc": "2.0",
        "method": "system.handoff",
        "params": params,
        "id": 1
    }
    
    response = await jsonrpc_handler.handle_request(json.dumps(jsonrpc_request))
    response_data = json.loads(response)
    
    if "error" in response_data:
        return JSONResponse(content=response_data["error"], status_code=400)
    
    return JSONResponse(content=response_data["result"])

# Async background tasks
async def log_jsonrpc_call(request_data: str, response_data: str):
    """Log JSON-RPC call for monitoring"""
    try:
        request = json.loads(request_data)
        response = json.loads(response_data)
        
        log_entry = {
            "call_id": str(uuid.uuid4()),
            "timestamp": datetime.utcnow().isoformat(),
            "transport": "HTTP",
            "method": request.get("method"),
            "params_size": len(json.dumps(request.get("params", {}))),
            "response_size": len(response_data),
            "has_error": "error" in response,
            "request_id": request.get("id")
        }
        
        # In production, this would go to a monitoring system
        logger.info(f"JSON-RPC HTTP call: {log_entry}")
        
    except Exception as e:
        logger.error(f"Failed to log JSON-RPC call: {e}")

async def log_jsonrpc_batch_call(request_data: str, response_data: str):
    """Log JSON-RPC batch call for monitoring"""
    try:
        requests = json.loads(request_data)
        responses = json.loads(response_data)
        
        log_entry = {
            "batch_id": str(uuid.uuid4()),
            "timestamp": datetime.utcnow().isoformat(),
            "transport": "HTTP",
            "batch_size": len(requests) if isinstance(requests, list) else 1,
            "request_size": len(request_data),
            "response_size": len(response_data),
            "response_count": len(responses) if isinstance(responses, list) else 1
        }
        
        logger.info(f"JSON-RPC HTTP batch call: {log_entry}")
        
    except Exception as e:
        logger.error(f"Failed to log JSON-RPC batch call: {e}")

# Error handlers
@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    return JSONResponse(
        status_code=404,
        content={
            "error": {
                "code": "NOT_FOUND",
                "message": f"Endpoint not found: {request.url.path}",
                "timestamp": datetime.utcnow().isoformat()
            }
        }
    )

@app.exception_handler(500)
async def internal_error_handler(request: Request, exc):
    logger.error(f"Internal server error: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An internal server error occurred",
                "timestamp": datetime.utcnow().isoformat()
            }
        }
    )

# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize system on startup"""
    global start_time
    start_time = time.time()
    logger.info("HTTP server starting up...")
    
    # Initialize agents and connections
    try:
        # Test JSON-RPC handler
        test_request = {
            "jsonrpc": "2.0",
            "method": "system.health_check",
            "id": 1
        }
        await jsonrpc_handler.handle_request(json.dumps(test_request))
        logger.info("JSON-RPC handler initialized successfully")
        
    except Exception as e:
        logger.error(f"Startup initialization error: {e}")

# Shutdown event
@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    logger.info("HTTP server shutting down...")
    
    # Log final stats
    logger.info(f"Final request stats: {request_stats}")

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "src.transport.http_server:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=False,
        access_log=True,
        log_level="info"
    )