import asyncio
import json
import uuid
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, Any, List, Optional

from ..mcp.server import MCPClient
from ..models.base import AgentType, ActionType, AgentAction
from ..memory.memory_manager import MemoryManager

class BaseAgent(ABC):
    def __init__(self, agent_id: str, agent_type: AgentType):
        self.agent_id = agent_id
        self.agent_type = agent_type
        self.mcp_client = MCPClient()
        self.memory_manager = MemoryManager()
        self.active_conversations = {}
    
    @abstractmethod
    async def process_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process an incoming request and return response"""
        pass
    
    async def log_action(self, lead_id: str, action_type: ActionType, 
                        context: Optional[Dict[str, Any]] = None,
                        dest_agent_type: Optional[AgentType] = None,
                        escalation_reason: Optional[str] = None) -> str:
        """Log an agent action"""
        action_id = str(uuid.uuid4())
        action = {
            "action_id": action_id,
            "timestamp": datetime.utcnow().isoformat(),
            "lead_id": lead_id,
            "action_type": action_type.value,
            "source_agent": self.agent_id,
            "source_agent_type": self.agent_type.value,
            "dest_agent_type": dest_agent_type.value if dest_agent_type else None,
            "handoff_context_json": json.dumps(context) if context else None,
            "escalation_reason": escalation_reason
        }
        
        await self.mcp_client.call_method("log_agent_action", {"action": action})
        return action_id
    
    async def log_interaction(self, lead_id: str, conversation_id: str,
                            channel: str, event_type: str, outcome: str = "none",
                            metadata: Optional[Dict[str, Any]] = None) -> str:
        """Log an interaction"""
        interaction_id = str(uuid.uuid4())
        interaction = {
            "interaction_id": interaction_id,
            "conversation_id": conversation_id,
            "lead_id": lead_id,
            "timestamp": datetime.utcnow().isoformat(),
            "channel": channel,
            "event_type": event_type,
            "agent_id": self.agent_id,
            "outcome": outcome,
            "metadata_json": json.dumps(metadata) if metadata else None
        }
        
        await self.mcp_client.call_method("log_interaction", {"interaction": interaction})
        return interaction_id
    
    async def get_lead_data(self, lead_id: str) -> Optional[Dict[str, Any]]:
        """Get lead data from MCP server"""
        response = await self.mcp_client.call_method("get_lead_by_id", {"lead_id": lead_id})
        return response.get("result")
    
    async def update_lead_data(self, lead_id: str, updates: Dict[str, Any]) -> bool:
        """Update lead data"""
        response = await self.mcp_client.call_method("update_lead", {
            "lead_id": lead_id,
            "updates": updates
        })
        return response.get("result", False)
    
    async def get_campaign_data(self, campaign_id: str) -> Optional[Dict[str, Any]]:
        """Get campaign data"""
        response = await self.mcp_client.call_method("get_campaigns", {
            "filters": {"campaign_id": campaign_id}
        })
        campaigns = response.get("result", [])
        return campaigns[0] if campaigns else None
    
    async def handoff_to_agent(self, lead_id: str, dest_agent_type: AgentType,
                             context: Dict[str, Any]) -> Dict[str, Any]:
        """Initiate handoff to another agent"""
        await self.log_action(
            lead_id=lead_id,
            action_type=ActionType.HANDOFF,
            context=context,
            dest_agent_type=dest_agent_type
        )
        
        return {
            "status": "handoff_initiated",
            "dest_agent_type": dest_agent_type.value,
            "context": context,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    async def escalate_to_manager(self, lead_id: str, reason: str,
                                context: Dict[str, Any]) -> Dict[str, Any]:
        """Escalate to human manager"""
        await self.log_action(
            lead_id=lead_id,
            action_type=ActionType.ESCALATE,
            context=context,
            dest_agent_type=AgentType.MANAGER,
            escalation_reason=reason
        )
        
        return {
            "status": "escalated",
            "reason": reason,
            "context": context,
            "timestamp": datetime.utcnow().isoformat()
        }