import asyncio
import json
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from enum import Enum
import uuid

from ..models.base import AgentType, ActionType
from ..agents.lead_triage_agent import LeadTriageAgent
from ..agents.engagement_agent import EngagementAgent
from ..agents.campaign_optimizer_agent import CampaignOptimizerAgent
from ..memory.memory_manager import MemoryManager

class HandoffStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"

class HandoffPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"

class HandoffManager:
    def __init__(self):
        self.agents = {
            AgentType.LEAD_TRIAGE: LeadTriageAgent(),
            AgentType.ENGAGEMENT: EngagementAgent(),
            AgentType.OPTIMIZER: CampaignOptimizerAgent()
        }
        self.memory_manager = MemoryManager()
        self.active_handoffs = {}
        self.handoff_queue = []
        self.handoff_history = []
        self.handoff_rules = self.initialize_handoff_rules()
    
    def initialize_handoff_rules(self) -> Dict[str, Any]:
        """Initialize handoff rules and conditions"""
        return {
            "triage_to_engagement": {
                "conditions": [
                    {"field": "lead_score", "operator": ">=", "value": 70},
                    {"field": "triage_category", "operator": "==", "value": "Campaign Qualified"}
                ],
                "priority": HandoffPriority.HIGH,
                "timeout_minutes": 5,
                "context_required": ["lead_score", "triage_category", "lead_data"]
            },
            "engagement_to_optimizer": {
                "conditions": [
                    {"field": "response_type", "operator": "==", "value": "demo_request"},
                    {"field": "sentiment", "operator": "==", "value": "positive"}
                ],
                "priority": HandoffPriority.HIGH,
                "timeout_minutes": 10,
                "context_required": ["engagement_history", "response_data"]
            },
            "any_to_manager": {
                "conditions": [
                    {"field": "escalation_reason", "operator": "in", "value": ["high_value", "complaint", "legal", "complex_request"]}
                ],
                "priority": HandoffPriority.URGENT,
                "timeout_minutes": 2,
                "context_required": ["escalation_reason", "full_context"]
            }
        }
    
    async def initiate_handoff(self, source_agent_type: AgentType, dest_agent_type: AgentType,
                             lead_id: str, context: Dict[str, Any],
                             priority: HandoffPriority = HandoffPriority.MEDIUM) -> str:
        """Initiate a handoff between agents"""
        handoff_id = str(uuid.uuid4())
        
        # Validate handoff request
        validation_result = await self.validate_handoff_request(
            source_agent_type, dest_agent_type, lead_id, context
        )
        
        if not validation_result["valid"]:
            raise ValueError(f"Invalid handoff request: {validation_result['reason']}")
        
        # Create handoff record
        handoff_record = {
            "handoff_id": handoff_id,
            "source_agent_type": source_agent_type.value,
            "dest_agent_type": dest_agent_type.value,
            "lead_id": lead_id,
            "context": context,
            "priority": priority.value,
            "status": HandoffStatus.PENDING.value,
            "created_at": datetime.utcnow().isoformat(),
            "timeout_at": (datetime.utcnow() + timedelta(minutes=self.get_timeout_for_handoff(source_agent_type, dest_agent_type))).isoformat(),
            "attempts": 0,
            "max_attempts": 3
        }
        
        # Store handoff record
        self.active_handoffs[handoff_id] = handoff_record
        
        # Add to queue based on priority
        await self.add_to_handoff_queue(handoff_record)
        
        # Start processing if not already running
        asyncio.create_task(self.process_handoff_queue())
        
        return handoff_id
    
    async def validate_handoff_request(self, source_agent_type: AgentType, dest_agent_type: AgentType,
                                     lead_id: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Validate handoff request against rules"""
        
        # Check if source agent exists
        if source_agent_type not in self.agents:
            return {"valid": False, "reason": f"Source agent not found: {source_agent_type.value}"}
        
        # Check if destination is manager (always allowed)
        if dest_agent_type == AgentType.MANAGER:
            return {"valid": True, "reason": "Manager escalation allowed"}
        
        # Check if destination agent exists
        if dest_agent_type not in self.agents:
            return {"valid": False, "reason": f"Destination agent not found: {dest_agent_type.value}"}
        
        # Check handoff rules
        rule_key = f"{source_agent_type.value.lower()}_to_{dest_agent_type.value.lower()}"
        if rule_key not in self.handoff_rules:
            return {"valid": False, "reason": f"No handoff rule defined for {rule_key}"}
        
        rule = self.handoff_rules[rule_key]
        
        # Validate conditions
        for condition in rule["conditions"]:
            field = condition["field"]
            operator = condition["operator"]
            expected_value = condition["value"]
            
            if field not in context:
                return {"valid": False, "reason": f"Required context field missing: {field}"}
            
            actual_value = context[field]
            
            if not self.evaluate_condition(actual_value, operator, expected_value):
                return {"valid": False, "reason": f"Condition not met: {field} {operator} {expected_value}"}
        
        # Validate required context
        for required_field in rule["context_required"]:
            if required_field not in context:
                return {"valid": False, "reason": f"Required context missing: {required_field}"}
        
        return {"valid": True, "reason": "Handoff request is valid"}
    
    def evaluate_condition(self, actual_value: Any, operator: str, expected_value: Any) -> bool:
        """Evaluate a single condition"""
        if operator == "==":
            return actual_value == expected_value
        elif operator == "!=":
            return actual_value != expected_value
        elif operator == ">=":
            return actual_value >= expected_value
        elif operator == "<=":
            return actual_value <= expected_value
        elif operator == ">":
            return actual_value > expected_value
        elif operator == "<":
            return actual_value < expected_value
        elif operator == "in":
            return actual_value in expected_value
        elif operator == "not_in":
            return actual_value not in expected_value
        else:
            return False
    
    async def add_to_handoff_queue(self, handoff_record: Dict[str, Any]):
        """Add handoff to priority queue"""
        # Insert based on priority
        priority_order = {
            HandoffPriority.URGENT.value: 0,
            HandoffPriority.HIGH.value: 1,
            HandoffPriority.MEDIUM.value: 2,
            HandoffPriority.LOW.value: 3
        }
        
        priority_value = priority_order.get(handoff_record["priority"], 3)
        
        # Find insertion position
        insertion_index = len(self.handoff_queue)
        for i, queued_handoff in enumerate(self.handoff_queue):
            queued_priority = priority_order.get(queued_handoff["priority"], 3)
            if priority_value < queued_priority:
                insertion_index = i
                break
        
        self.handoff_queue.insert(insertion_index, handoff_record)
    
    async def process_handoff_queue(self):
        """Process handoffs in priority order"""
        while self.handoff_queue:
            handoff_record = self.handoff_queue.pop(0)
            handoff_id = handoff_record["handoff_id"]
            
            try:
                # Update status
                handoff_record["status"] = HandoffStatus.IN_PROGRESS.value
                handoff_record["started_at"] = datetime.utcnow().isoformat()
                handoff_record["attempts"] += 1
                
                # Execute handoff
                result = await self.execute_handoff(handoff_record)
                
                if result["success"]:
                    handoff_record["status"] = HandoffStatus.COMPLETED.value
                    handoff_record["completed_at"] = datetime.utcnow().isoformat()
                    handoff_record["result"] = result
                else:
                    # Handle failure
                    if handoff_record["attempts"] < handoff_record["max_attempts"]:
                        # Retry after delay
                        handoff_record["status"] = HandoffStatus.PENDING.value
                        await asyncio.sleep(2 ** handoff_record["attempts"])  # Exponential backoff
                        await self.add_to_handoff_queue(handoff_record)
                    else:
                        handoff_record["status"] = HandoffStatus.FAILED.value
                        handoff_record["failed_at"] = datetime.utcnow().isoformat()
                        handoff_record["failure_reason"] = result.get("error", "Max attempts exceeded")
                
                # Move to history
                self.handoff_history.append(handoff_record)
                if handoff_id in self.active_handoffs:
                    del self.active_handoffs[handoff_id]
                
            except Exception as e:
                # Handle unexpected errors
                handoff_record["status"] = HandoffStatus.FAILED.value
                handoff_record["failed_at"] = datetime.utcnow().isoformat()
                handoff_record["failure_reason"] = str(e)
                
                self.handoff_history.append(handoff_record)
                if handoff_id in self.active_handoffs:
                    del self.active_handoffs[handoff_id]
    
    async def execute_handoff(self, handoff_record: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the actual handoff between agents"""
        try:
            source_agent_type = AgentType(handoff_record["source_agent_type"])
            dest_agent_type = AgentType(handoff_record["dest_agent_type"])
            lead_id = handoff_record["lead_id"]
            context = handoff_record["context"]
            
            # Get agents
            source_agent = self.agents.get(source_agent_type)
            
            if dest_agent_type == AgentType.MANAGER:
                # Handle manager escalation
                result = await self.escalate_to_manager(source_agent, lead_id, context)
            else:
                dest_agent = self.agents.get(dest_agent_type)
                if not dest_agent:
                    return {"success": False, "error": f"Destination agent not available: {dest_agent_type.value}"}
                
                # Perform handoff
                result = await self.perform_agent_to_agent_handoff(
                    source_agent, dest_agent, lead_id, context
                )
            
            # Store handoff in memory
            await self.store_handoff_in_memory(handoff_record, result)
            
            return {"success": True, "result": result}
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def perform_agent_to_agent_handoff(self, source_agent, dest_agent,
                                           lead_id: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Perform handoff between two agents"""
        
        # Log handoff in source agent
        await source_agent.log_action(
            lead_id=lead_id,
            action_type=ActionType.HANDOFF,
            context=context,
            dest_agent_type=dest_agent.agent_type
        )
        
        # Prepare handoff context with memory consolidation
        consolidated_context = await self.prepare_handoff_context(lead_id, context)
        
        # Notify destination agent
        handoff_request = {
            "type": "handoff_received",
            "lead_id": lead_id,
            "source_agent_type": source_agent.agent_type.value,
            "context": consolidated_context
        }
        
        # Process handoff in destination agent
        dest_result = await dest_agent.process_request(handoff_request)
        
        # Update agent assignments
        await self.update_agent_assignment(lead_id, dest_agent.agent_type)
        
        return {
            "handoff_completed": True,
            "source_agent": source_agent.agent_id,
            "dest_agent": dest_agent.agent_id,
            "dest_response": dest_result,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    async def escalate_to_manager(self, source_agent, lead_id: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Escalate to human manager"""
        escalation_reason = context.get("escalation_reason", "general")
        
        # Log escalation in source agent
        await source_agent.escalate_to_manager(lead_id, escalation_reason, context)
        
        # Create manager notification
        manager_notification = {
            "type": "escalation",
            "lead_id": lead_id,
            "escalation_reason": escalation_reason,
            "source_agent": source_agent.agent_id,
            "context": context,
            "priority": self.get_escalation_priority(escalation_reason),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Store escalation for manager dashboard
        await self.store_escalation_for_manager(manager_notification)
        
        return {
            "escalated": True,
            "escalation_id": str(uuid.uuid4()),
            "manager_notification": manager_notification,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    async def prepare_handoff_context(self, lead_id: str, base_context: Dict[str, Any]) -> Dict[str, Any]:
        """Prepare comprehensive context for handoff"""
        
        # Get consolidated memory
        memory_consolidation = await self.memory_manager.consolidate_memories(lead_id)
        
        # Get recent interactions
        source_agent = None
        for agent in self.agents.values():
            interactions = await agent.mcp_client.call_method("get_interactions", {"lead_id": lead_id})
            if interactions.get("result"):
                # Found interactions, use this agent's client
                source_agent = agent
                break
        
        recent_interactions = []
        if source_agent:
            interactions_response = await source_agent.mcp_client.call_method("get_interactions", {"lead_id": lead_id})
            all_interactions = interactions_response.get("result", [])
            # Get last 10 interactions
            recent_interactions = sorted(all_interactions, key=lambda x: x.get("timestamp", ""), reverse=True)[:10]
        
        # Build comprehensive context
        comprehensive_context = {
            **base_context,
            "memory_insights": memory_consolidation.get("insights", []),
            "recent_interactions": recent_interactions,
            "handoff_timestamp": datetime.utcnow().isoformat()
        }
        
        return comprehensive_context
    
    async def update_agent_assignment(self, lead_id: str, new_agent_type: AgentType):
        """Update lead's assigned agent"""
        # This would update the lead record in the database
        # For now, we'll use the MCP client to update the lead
        if self.agents:
            any_agent = list(self.agents.values())[0]
            await any_agent.update_lead_data(lead_id, {
                "assigned_agent": new_agent_type.value,
                "last_handoff": datetime.utcnow().isoformat()
            })
    
    def get_timeout_for_handoff(self, source_agent_type: AgentType, dest_agent_type: AgentType) -> int:
        """Get timeout in minutes for handoff type"""
        rule_key = f"{source_agent_type.value.lower()}_to_{dest_agent_type.value.lower()}"
        
        if dest_agent_type == AgentType.MANAGER:
            rule_key = "any_to_manager"
        
        rule = self.handoff_rules.get(rule_key, {})
        return rule.get("timeout_minutes", 10)
    
    def get_escalation_priority(self, escalation_reason: str) -> str:
        """Get priority level for escalation reason"""
        priority_mapping = {
            "high_value": "urgent",
            "complaint": "high", 
            "legal": "urgent",
            "complex_request": "medium",
            "technical_issue": "medium",
            "general": "low"
        }
        
        return priority_mapping.get(escalation_reason, "medium")
    
    async def store_handoff_in_memory(self, handoff_record: Dict[str, Any], result: Dict[str, Any]):
        """Store successful handoff pattern in episodic memory"""
        if result.get("success", False):
            # Create episodic memory entry for successful handoff
            action_sequence = [
                {"action": "validate_handoff", "result": "passed"},
                {"action": "queue_handoff", "priority": handoff_record["priority"]},
                {"action": "execute_handoff", "result": "success"},
                {"action": "update_assignment", "new_agent": handoff_record["dest_agent_type"]}
            ]
            
            await self.memory_manager.store_episodic_memory(
                scenario=f"handoff_{handoff_record['source_agent_type']}_to_{handoff_record['dest_agent_type']}",
                action_sequence=action_sequence,
                outcome_score=0.9,  # High score for successful handoff
                notes=f"Successful handoff for lead {handoff_record['lead_id']}"
            )
    
    async def store_escalation_for_manager(self, manager_notification: Dict[str, Any]):
        """Store escalation in memory for manager review"""
        # Store in short-term memory for immediate attention
        await self.memory_manager.store_short_term_memory(
            conversation_id=f"escalation-{manager_notification['lead_id']}",
            lead_id=manager_notification["lead_id"],
            content=manager_notification,
            expires_at=datetime.utcnow() + timedelta(hours=24)  # Escalations expire after 24 hours
        )
    
    def get_handoff_status(self, handoff_id: str) -> Optional[Dict[str, Any]]:
        """Get status of a handoff"""
        if handoff_id in self.active_handoffs:
            return self.active_handoffs[handoff_id]
        
        # Check history
        for handoff in self.handoff_history:
            if handoff["handoff_id"] == handoff_id:
                return handoff
        
        return None
    
    def get_handoff_metrics(self) -> Dict[str, Any]:
        """Get handoff performance metrics"""
        total_handoffs = len(self.handoff_history)
        
        if total_handoffs == 0:
            return {
                "total_handoffs": 0,
                "success_rate": 0.0,
                "average_processing_time": 0.0,
                "active_handoffs": len(self.active_handoffs),
                "queued_handoffs": len(self.handoff_queue)
            }
        
        successful_handoffs = len([h for h in self.handoff_history if h["status"] == HandoffStatus.COMPLETED.value])
        success_rate = successful_handoffs / total_handoffs
        
        # Calculate average processing time for completed handoffs
        processing_times = []
        for handoff in self.handoff_history:
            if handoff["status"] == HandoffStatus.COMPLETED.value:
                started = datetime.fromisoformat(handoff.get("started_at", handoff["created_at"]))
                completed = datetime.fromisoformat(handoff["completed_at"])
                processing_times.append((completed - started).total_seconds())
        
        avg_processing_time = sum(processing_times) / len(processing_times) if processing_times else 0.0
        
        return {
            "total_handoffs": total_handoffs,
            "successful_handoffs": successful_handoffs,
            "failed_handoffs": total_handoffs - successful_handoffs,
            "success_rate": success_rate,
            "average_processing_time_seconds": avg_processing_time,
            "active_handoffs": len(self.active_handoffs),
            "queued_handoffs": len(self.handoff_queue),
            "timestamp": datetime.utcnow().isoformat()
        }

# Singleton instance
handoff_manager = HandoffManager()