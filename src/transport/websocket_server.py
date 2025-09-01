import asyncio
import websockets
import json
import uuid
from datetime import datetime
from typing import Dict, Set, Any
import logging

from ..communication.jsonrpc_handler import JSONRPCHandler, JSONRPCBatchHandler
from ..config import settings

logger = logging.getLogger(__name__)

class WebSocketServer:
    def __init__(self):
        self.jsonrpc_handler = JSONRPCHandler()
        self.batch_handler = JSONRPCBatchHandler(self.jsonrpc_handler)
        self.active_sessions: Dict[str, Dict[str, Any]] = {}
        self.message_stats: Dict[str, Dict[str, int]] = {}
    
    async def start_server(self):
        """Start the WebSocket server"""
        logger.info(f"Starting WebSocket server on {settings.HOST}:{settings.WEBSOCKET_PORT}")
        
        async with websockets.serve(
            self.handle_connection,
            settings.HOST,
            settings.WEBSOCKET_PORT,
            ping_interval=30,
            ping_timeout=10,
            max_size=1024*1024,  # 1MB max message size
            max_queue=32
        ) as server:
            logger.info("WebSocket server started")
            await server.wait_closed()
    
    async def handle_connection(self, websocket, path):
        """Handle new WebSocket connection"""
        session_id = str(uuid.uuid4())
        session_info = {
            "session_id": session_id,
            "connected_at": datetime.utcnow(),
            "websocket": websocket,
            "path": path,
            "messages_sent": 0,
            "messages_received": 0,
            "bytes_in": 0,
            "bytes_out": 0
        }
        
        self.active_sessions[session_id] = session_info
        self.message_stats[session_id] = {
            "messages_sent": 0,
            "messages_received": 0,
            "bytes_in": 0,
            "bytes_out": 0
        }
        
        logger.info(f"New WebSocket connection: {session_id} from {websocket.remote_address}")
        
        try:
            # Send welcome message
            welcome_message = {
                "type": "connection_established",
                "session_id": session_id,
                "timestamp": datetime.utcnow().isoformat(),
                "server_info": {
                    "name": "Marketing Multi-Agent System",
                    "version": "1.0.0",
                    "protocols": ["jsonrpc-2.0"]
                }
            }
            await self.send_message(websocket, session_id, json.dumps(welcome_message))
            
            # Handle messages
            async for raw_message in websocket:
                await self.handle_message(websocket, session_id, raw_message)
                
        except websockets.exceptions.ConnectionClosed:
            logger.info(f"WebSocket connection closed: {session_id}")
        except Exception as e:
            logger.error(f"WebSocket error for session {session_id}: {e}")
        finally:
            # Clean up session
            await self.cleanup_session(session_id)
    
    async def handle_message(self, websocket, session_id: str, raw_message: str):
        """Handle incoming WebSocket message"""
        try:
            # Update stats
            self.message_stats[session_id]["messages_received"] += 1
            self.message_stats[session_id]["bytes_in"] += len(raw_message.encode('utf-8'))
            
            # Log message reception
            await self.log_transport_event(session_id, "message_received", {
                "message_size": len(raw_message.encode('utf-8')),
                "timestamp": datetime.utcnow().isoformat()
            })
            
            # Parse message
            message = json.loads(raw_message)
            
            # Handle different message types
            if message.get("type") == "ping":
                await self.handle_ping(websocket, session_id, message)
            elif message.get("type") == "jsonrpc_batch":
                await self.handle_batch_jsonrpc(websocket, session_id, message.get("requests", []))
            elif "jsonrpc" in message:
                await self.handle_jsonrpc(websocket, session_id, raw_message)
            else:
                await self.handle_custom_message(websocket, session_id, message)
                
        except json.JSONDecodeError:
            error_response = {
                "type": "error",
                "error": {
                    "code": "INVALID_JSON",
                    "message": "Invalid JSON format"
                },
                "timestamp": datetime.utcnow().isoformat()
            }
            await self.send_message(websocket, session_id, json.dumps(error_response))
            
        except Exception as e:
            logger.error(f"Message handling error for session {session_id}: {e}")
            error_response = {
                "type": "error",
                "error": {
                    "code": "PROCESSING_ERROR",
                    "message": str(e)
                },
                "timestamp": datetime.utcnow().isoformat()
            }
            await self.send_message(websocket, session_id, json.dumps(error_response))
    
    async def handle_ping(self, websocket, session_id: str, message: Dict[str, Any]):
        """Handle ping message"""
        pong_response = {
            "type": "pong",
            "timestamp": datetime.utcnow().isoformat(),
            "session_id": session_id
        }
        
        if "ping_id" in message:
            pong_response["ping_id"] = message["ping_id"]
            
        await self.send_message(websocket, session_id, json.dumps(pong_response))
    
    async def handle_jsonrpc(self, websocket, session_id: str, request_data: str):
        """Handle JSON-RPC request"""
        start_time = datetime.utcnow()
        
        # Process request through JSON-RPC handler
        response_data = await self.jsonrpc_handler.handle_request(request_data)
        
        # Calculate processing time
        processing_time = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        # Log RPC call
        await self.log_transport_event(session_id, "jsonrpc_call", {
            "processing_time_ms": processing_time,
            "request_size": len(request_data.encode('utf-8')),
            "response_size": len(response_data.encode('utf-8')),
            "timestamp": datetime.utcnow().isoformat()
        })
        
        # Send response
        await self.send_message(websocket, session_id, response_data)
    
    async def handle_batch_jsonrpc(self, websocket, session_id: str, requests: list):
        """Handle batch JSON-RPC requests"""
        start_time = datetime.utcnow()
        
        # Convert requests to JSON string for batch handler
        batch_data = json.dumps(requests)
        
        # Process batch through batch handler
        response_data = await self.batch_handler.handle_batch_request(batch_data)
        
        # Calculate processing time
        processing_time = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        # Log batch RPC call
        await self.log_transport_event(session_id, "jsonrpc_batch_call", {
            "batch_size": len(requests),
            "processing_time_ms": processing_time,
            "request_size": len(batch_data.encode('utf-8')),
            "response_size": len(response_data.encode('utf-8')),
            "timestamp": datetime.utcnow().isoformat()
        })
        
        # Wrap response in WebSocket message format
        ws_response = {
            "type": "jsonrpc_batch_response",
            "responses": json.loads(response_data),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.send_message(websocket, session_id, json.dumps(ws_response))
    
    async def handle_custom_message(self, websocket, session_id: str, message: Dict[str, Any]):
        """Handle custom message types"""
        message_type = message.get("type")
        
        if message_type == "subscribe":
            await self.handle_subscription(websocket, session_id, message)
        elif message_type == "unsubscribe":
            await self.handle_unsubscription(websocket, session_id, message)
        elif message_type == "get_session_info":
            await self.send_session_info(websocket, session_id)
        else:
            error_response = {
                "type": "error",
                "error": {
                    "code": "UNKNOWN_MESSAGE_TYPE",
                    "message": f"Unknown message type: {message_type}"
                },
                "timestamp": datetime.utcnow().isoformat()
            }
            await self.send_message(websocket, session_id, json.dumps(error_response))
    
    async def handle_subscription(self, websocket, session_id: str, message: Dict[str, Any]):
        """Handle subscription requests"""
        topic = message.get("topic")
        if not topic:
            error_response = {
                "type": "error",
                "error": {
                    "code": "INVALID_SUBSCRIPTION",
                    "message": "Topic is required for subscription"
                },
                "timestamp": datetime.utcnow().isoformat()
            }
            await self.send_message(websocket, session_id, json.dumps(error_response))
            return
        
        # Add subscription to session
        session = self.active_sessions.get(session_id)
        if session:
            if "subscriptions" not in session:
                session["subscriptions"] = set()
            session["subscriptions"].add(topic)
            
            response = {
                "type": "subscription_confirmed",
                "topic": topic,
                "session_id": session_id,
                "timestamp": datetime.utcnow().isoformat()
            }
            await self.send_message(websocket, session_id, json.dumps(response))
    
    async def handle_unsubscription(self, websocket, session_id: str, message: Dict[str, Any]):
        """Handle unsubscription requests"""
        topic = message.get("topic")
        session = self.active_sessions.get(session_id)
        
        if session and "subscriptions" in session and topic in session["subscriptions"]:
            session["subscriptions"].remove(topic)
            
            response = {
                "type": "unsubscription_confirmed",
                "topic": topic,
                "session_id": session_id,
                "timestamp": datetime.utcnow().isoformat()
            }
            await self.send_message(websocket, session_id, json.dumps(response))
    
    async def send_session_info(self, websocket, session_id: str):
        """Send session information to client"""
        session = self.active_sessions.get(session_id)
        stats = self.message_stats.get(session_id, {})
        
        if session:
            info = {
                "type": "session_info",
                "session_id": session_id,
                "connected_at": session["connected_at"].isoformat(),
                "subscriptions": list(session.get("subscriptions", [])),
                "message_stats": stats,
                "timestamp": datetime.utcnow().isoformat()
            }
            await self.send_message(websocket, session_id, json.dumps(info))
    
    async def send_message(self, websocket, session_id: str, message: str):
        """Send message to WebSocket client"""
        try:
            await websocket.send(message)
            
            # Update stats
            self.message_stats[session_id]["messages_sent"] += 1
            self.message_stats[session_id]["bytes_out"] += len(message.encode('utf-8'))
            
        except websockets.exceptions.ConnectionClosed:
            logger.warning(f"Attempted to send message to closed connection: {session_id}")
        except Exception as e:
            logger.error(f"Failed to send message to {session_id}: {e}")
    
    async def broadcast_to_subscribers(self, topic: str, message: Dict[str, Any]):
        """Broadcast message to all subscribers of a topic"""
        broadcast_message = {
            "type": "broadcast",
            "topic": topic,
            "data": message,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        message_json = json.dumps(broadcast_message)
        
        # Send to all subscribed sessions
        for session_id, session in self.active_sessions.items():
            if "subscriptions" in session and topic in session["subscriptions"]:
                websocket = session["websocket"]
                await self.send_message(websocket, session_id, message_json)
    
    async def log_transport_event(self, session_id: str, event_type: str, metadata: Dict[str, Any]):
        """Log transport-level events"""
        log_entry = {
            "session_id": session_id,
            "event_type": event_type,
            "metadata": metadata,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # In production, this would go to a proper logging/monitoring system
        logger.info(f"WebSocket transport event: {log_entry}")
    
    async def cleanup_session(self, session_id: str):
        """Clean up session data"""
        # Log final session stats
        if session_id in self.active_sessions:
            session = self.active_sessions[session_id]
            stats = self.message_stats.get(session_id, {})
            
            await self.log_transport_event(session_id, "session_closed", {
                "duration_seconds": (datetime.utcnow() - session["connected_at"]).total_seconds(),
                "final_stats": stats
            })
            
            # Remove from active sessions
            del self.active_sessions[session_id]
        
        if session_id in self.message_stats:
            del self.message_stats[session_id]
    
    def get_session_metrics(self) -> Dict[str, Any]:
        """Get current session metrics"""
        return {
            "active_sessions": len(self.active_sessions),
            "total_messages_sent": sum(stats.get("messages_sent", 0) for stats in self.message_stats.values()),
            "total_messages_received": sum(stats.get("messages_received", 0) for stats in self.message_stats.values()),
            "total_bytes_in": sum(stats.get("bytes_in", 0) for stats in self.message_stats.values()),
            "total_bytes_out": sum(stats.get("bytes_out", 0) for stats in self.message_stats.values()),
            "timestamp": datetime.utcnow().isoformat()
        }

# WebSocket client for testing
class WebSocketClient:
    def __init__(self, uri: str):
        self.uri = uri
        self.websocket = None
        self.session_id = None
    
    async def connect(self):
        """Connect to WebSocket server"""
        self.websocket = await websockets.connect(self.uri)
        
        # Wait for welcome message
        welcome_message = await self.websocket.recv()
        welcome_data = json.loads(welcome_message)
        self.session_id = welcome_data.get("session_id")
        
        logger.info(f"Connected to WebSocket server. Session ID: {self.session_id}")
        
        return welcome_data
    
    async def send_jsonrpc(self, method: str, params: Dict[str, Any] = None, request_id: Any = None):
        """Send JSON-RPC request"""
        request = {
            "jsonrpc": "2.0",
            "method": method
        }
        
        if params:
            request["params"] = params
            
        if request_id is not None:
            request["id"] = request_id
        
        await self.websocket.send(json.dumps(request))
        
        # Wait for response if request has ID
        if request_id is not None:
            response = await self.websocket.recv()
            return json.loads(response)
    
    async def subscribe(self, topic: str):
        """Subscribe to a topic"""
        message = {
            "type": "subscribe",
            "topic": topic
        }
        
        await self.websocket.send(json.dumps(message))
        
        # Wait for confirmation
        response = await self.websocket.recv()
        return json.loads(response)
    
    async def ping(self, ping_id: str = None):
        """Send ping message"""
        message = {
            "type": "ping"
        }
        
        if ping_id:
            message["ping_id"] = ping_id
        
        await self.websocket.send(json.dumps(message))
        
        # Wait for pong
        response = await self.websocket.recv()
        return json.loads(response)
    
    async def close(self):
        """Close WebSocket connection"""
        if self.websocket:
            await self.websocket.close()
            logger.info(f"Closed WebSocket connection. Session ID: {self.session_id}")

if __name__ == "__main__":
    # Start WebSocket server
    async def main():
        server = WebSocketServer()
        await server.start_server()
    
    asyncio.run(main())