import asyncio
import json
import uuid
from typing import Dict, Any, Optional, Callable
from datetime import datetime
import logging

from ..agents.lead_triage_agent import LeadTriageAgent
from ..agents.engagement_agent import EngagementAgent
from ..agents.campaign_optimizer_agent import CampaignOptimizerAgent
from ..models.base import AgentType

logger = logging.getLogger(__name__)

class JSONRPCHandler:
    def __init__(self):
        self.agents = {}
        self.active_calls = {}
        self.initialize_agents()
    
    def initialize_agents(self):
        """Initialize all agents"""
        self.agents = {
            AgentType.LEAD_TRIAGE: LeadTriageAgent(),
            AgentType.ENGAGEMENT: EngagementAgent(),
            AgentType.OPTIMIZER: CampaignOptimizerAgent()
        }
    
    async def handle_request(self, request_data: str) -> str:
        """Handle incoming JSON-RPC request"""
        try:
            # Parse JSON-RPC request
            request = json.loads(request_data)
            
            # Validate JSON-RPC format
            if not self.validate_jsonrpc_request(request):
                return self.create_error_response(
                    request.get("id"),
                    -32600,
                    "Invalid Request"
                )
            
            # Log the request
            await self.log_rpc_call(request, "incoming")
            
            # Route to appropriate agent
            response = await self.route_request(request)
            
            # Log the response
            await self.log_rpc_call(response, "outgoing")
            
            return json.dumps(response)
            
        except json.JSONDecodeError:
            return self.create_error_response(
                None,
                -32700,
                "Parse error"
            )
        except Exception as e:
            logger.error(f"Request handling error: {e}")
            return self.create_error_response(
                request.get("id") if 'request' in locals() else None,
                -32603,
                "Internal error"
            )
    
    def validate_jsonrpc_request(self, request: Dict[str, Any]) -> bool:
        """Validate JSON-RPC 2.0 request format"""
        required_fields = ["jsonrpc", "method"]
        
        # Check required fields
        for field in required_fields:
            if field not in request:
                return False
        
        # Check JSON-RPC version
        if request["jsonrpc"] != "2.0":
            return False
        
        # Check method format
        if not isinstance(request["method"], str):
            return False
        
        return True
    
    async def route_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Route request to appropriate agent"""
        method = request["method"]
        params = request.get("params", {})
        request_id = request.get("id")
        
        try:
            # Parse method to determine target agent
            if method.startswith("triage."):
                agent_type = AgentType.LEAD_TRIAGE
                method_name = method[7:]  # Remove "triage." prefix
            elif method.startswith("engagement."):
                agent_type = AgentType.ENGAGEMENT
                method_name = method[11:]  # Remove "engagement." prefix
            elif method.startswith("optimizer."):
                agent_type = AgentType.OPTIMIZER
                method_name = method[10:]  # Remove "optimizer." prefix
            elif method.startswith("system."):
                return await self.handle_system_method(method[7:], params, request_id)
            else:
                return self.create_error_response(
                    request_id,
                    -32601,
                    "Method not found"
                )
            
            # Get the agent
            agent = self.agents.get(agent_type)
            if not agent:
                return self.create_error_response(
                    request_id,
                    -32601,
                    f"Agent not available: {agent_type.value}"
                )
            
            # Prepare agent request
            agent_request = {
                "type": method_name,
                **params
            }
            
            # Execute agent request
            result = await agent.process_request(agent_request)
            
            # Return success response
            return self.create_success_response(request_id, result)
            
        except Exception as e:
            logger.error(f"Request routing error: {e}")
            return self.create_error_response(
                request_id,
                -32603,
                f"Internal error: {str(e)}"
            )
    
    async def handle_system_method(self, method: str, params: Dict[str, Any], 
                                 request_id: Optional[Any]) -> Dict[str, Any]:
        """Handle system-level methods"""
        if method == "health_check":
            return self.create_success_response(request_id, {
                "status": "healthy",
                "timestamp": datetime.utcnow().isoformat(),
                "agents": list(self.agents.keys())
            })
        
        elif method == "agent_status":
            agent_statuses = {}
            for agent_type, agent in self.agents.items():
                agent_statuses[agent_type.value] = {
                    "agent_id": agent.agent_id,
                    "active_conversations": len(agent.active_conversations),
                    "status": "active"
                }
            
            return self.create_success_response(request_id, agent_statuses)
        
        elif method == "handoff":
            return await self.handle_agent_handoff(params, request_id)
        
        else:
            return self.create_error_response(
                request_id,
                -32601,
                f"System method not found: {method}"
            )
    
    async def handle_agent_handoff(self, params: Dict[str, Any], 
                                 request_id: Optional[Any]) -> Dict[str, Any]:
        """Handle agent-to-agent handoff"""
        try:
            source_agent_type = AgentType(params.get("source_agent_type"))
            dest_agent_type = AgentType(params.get("dest_agent_type"))
            lead_id = params.get("lead_id")
            context = params.get("context", {})
            
            if not lead_id:
                return self.create_error_response(
                    request_id,
                    -32602,
                    "lead_id is required for handoff"
                )
            
            # Get source agent
            source_agent = self.agents.get(source_agent_type)
            if not source_agent:
                return self.create_error_response(
                    request_id,
                    -32602,
                    f"Source agent not found: {source_agent_type.value}"
                )
            
            # Perform handoff using source agent
            handoff_result = await source_agent.handoff_to_agent(
                lead_id=lead_id,
                dest_agent_type=dest_agent_type,
                context=context
            )
            
            # If destination agent exists, notify it of the handoff
            dest_agent = self.agents.get(dest_agent_type)
            if dest_agent:
                handoff_notification = {
                    "type": "handoff_received",
                    "lead_id": lead_id,
                    "source_agent_type": source_agent_type.value,
                    "context": context
                }
                
                # Process handoff in destination agent
                await dest_agent.process_request(handoff_notification)
            
            return self.create_success_response(request_id, handoff_result)
            
        except Exception as e:
            logger.error(f"Handoff error: {e}")
            return self.create_error_response(
                request_id,
                -32603,
                f"Handoff failed: {str(e)}"
            )
    
    def create_success_response(self, request_id: Optional[Any], 
                              result: Any) -> Dict[str, Any]:
        """Create a successful JSON-RPC response"""
        response = {
            "jsonrpc": "2.0",
            "result": result
        }
        
        if request_id is not None:
            response["id"] = request_id
        
        return response
    
    def create_error_response(self, request_id: Optional[Any], 
                            code: int, message: str, 
                            data: Optional[Any] = None) -> str:
        """Create an error JSON-RPC response"""
        error = {
            "code": code,
            "message": message
        }
        
        if data is not None:
            error["data"] = data
        
        response = {
            "jsonrpc": "2.0",
            "error": error
        }
        
        if request_id is not None:
            response["id"] = request_id
        
        return json.dumps(response)
    
    async def log_rpc_call(self, request_or_response: Dict[str, Any], 
                          direction: str):
        """Log JSON-RPC calls for monitoring"""
        try:
            log_entry = {
                "rpc_id": str(uuid.uuid4()),
                "timestamp": datetime.utcnow().isoformat(),
                "direction": direction,
                "method": request_or_response.get("method"),
                "params_size": len(json.dumps(request_or_response.get("params", {}))),
                "has_error": "error" in request_or_response,
                "request_id": request_or_response.get("id")
            }
            
            # In a real system, this would go to a proper logging system
            logger.info(f"JSON-RPC {direction}: {log_entry}")
            
        except Exception as e:
            logger.error(f"RPC logging failed: {e}")

class JSONRPCClient:
    def __init__(self, handler: JSONRPCHandler):
        self.handler = handler
        self.request_counter = 0
    
    async def call_method(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Make a JSON-RPC method call"""
        self.request_counter += 1
        
        request = {
            "jsonrpc": "2.0",
            "method": method,
            "id": self.request_counter
        }
        
        if params:
            request["params"] = params
        
        # Send request to handler
        response_str = await self.handler.handle_request(json.dumps(request))
        response = json.loads(response_str)
        
        return response
    
    async def send_notification(self, method: str, params: Optional[Dict[str, Any]] = None):
        """Send a JSON-RPC notification (no response expected)"""
        request = {
            "jsonrpc": "2.0",
            "method": method
        }
        
        if params:
            request["params"] = params
        
        # Send notification to handler (no ID means no response expected)
        await self.handler.handle_request(json.dumps(request))

# Batch request handler
class JSONRPCBatchHandler:
    def __init__(self, single_handler: JSONRPCHandler):
        self.single_handler = single_handler
    
    async def handle_batch_request(self, batch_data: str) -> str:
        """Handle batch JSON-RPC requests"""
        try:
            batch_requests = json.loads(batch_data)
            
            if not isinstance(batch_requests, list):
                return self.single_handler.create_error_response(
                    None,
                    -32600,
                    "Invalid Request: Batch must be an array"
                )
            
            if len(batch_requests) == 0:
                return self.single_handler.create_error_response(
                    None,
                    -32600,
                    "Invalid Request: Batch cannot be empty"
                )
            
            # Process all requests concurrently
            tasks = []
            for request in batch_requests:
                task = self.single_handler.handle_request(json.dumps(request))
                tasks.append(task)
            
            # Wait for all responses
            responses = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Filter out notifications (requests without ID)
            batch_response = []
            for i, response in enumerate(responses):
                if isinstance(response, Exception):
                    error_response = self.single_handler.create_error_response(
                        batch_requests[i].get("id"),
                        -32603,
                        f"Internal error: {str(response)}"
                    )
                    batch_response.append(json.loads(error_response))
                else:
                    response_dict = json.loads(response)
                    # Only include responses for requests with ID
                    if "id" in response_dict:
                        batch_response.append(response_dict)
            
            # Return batch response
            return json.dumps(batch_response)
            
        except json.JSONDecodeError:
            return self.single_handler.create_error_response(
                None,
                -32700,
                "Parse error"
            )
        except Exception as e:
            logger.error(f"Batch request handling error: {e}")
            return self.single_handler.create_error_response(
                None,
                -32603,
                "Internal error"
            )