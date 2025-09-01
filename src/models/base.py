from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum

class AgentType(str, Enum):
    LEAD_TRIAGE = "LeadTriage"
    ENGAGEMENT = "Engagement"
    OPTIMIZER = "Optimizer"
    MANAGER = "Manager"

class LeadStatus(str, Enum):
    NEW = "New"
    OPEN = "Open"
    QUALIFIED = "Qualified"
    UNQUALIFIED = "Unqualified"
    CONVERTED = "Converted"

class TriageCategory(str, Enum):
    CAMPAIGN_QUALIFIED = "Campaign Qualified"
    COLD_LEAD = "Cold Lead"
    GENERAL_INQUIRY = "General Inquiry"

class ActionType(str, Enum):
    TRIAGE = "triage"
    OUTREACH = "outreach"
    OPTIMIZE = "optimize"
    HANDOFF = "handoff"
    ESCALATE = "escalate"

class Lead(BaseModel):
    lead_id: str
    created_at: datetime
    last_active_at: Optional[datetime] = None
    source: str
    campaign_id: Optional[str] = None
    triage_category: Optional[TriageCategory] = None
    lead_status: LeadStatus = LeadStatus.NEW
    lead_score: Optional[float] = Field(None, ge=0, le=100)
    company_size: Optional[str] = None
    industry: Optional[str] = None
    persona: Optional[str] = None
    region: Optional[str] = None
    preferred_channel: Optional[str] = None
    gdpr_consent: bool = False
    email: Optional[str] = None
    phone: Optional[str] = None
    assigned_engagement_agent: Optional[str] = None

class Campaign(BaseModel):
    campaign_id: str
    name: str
    objective: str
    start_date: datetime
    end_date: Optional[datetime] = None
    channel_mix: List[str] = []
    daily_budget_usd: Optional[float] = None
    total_budget_usd: Optional[float] = None
    owner_email: str
    primary_region: str
    target_personas: List[str] = []
    kpi: str

class Interaction(BaseModel):
    interaction_id: str
    conversation_id: str
    lead_id: str
    campaign_id: Optional[str] = None
    timestamp: datetime
    channel: str
    event_type: str
    agent_id: Optional[str] = None
    variant_id: Optional[str] = None
    outcome: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None

class AgentAction(BaseModel):
    action_id: str
    timestamp: datetime
    conversation_id: Optional[str] = None
    lead_id: str
    action_type: ActionType
    source_agent: str
    source_agent_type: AgentType
    dest_agent_type: Optional[AgentType] = None
    handoff_context_json: Optional[Dict[str, Any]] = None
    escalation_reason: Optional[str] = None

class Memory(BaseModel):
    memory_id: str
    created_at: datetime
    expires_at: Optional[datetime] = None
    memory_type: str
    content: Dict[str, Any]
    
class ShortTermMemory(Memory):
    conversation_id: str
    lead_id: str
    last_utterance_summary: str
    active_intent: str
    slots_json: Dict[str, Any]

class LongTermMemory(Memory):
    lead_id: str
    region: Optional[str] = None
    industry: Optional[str] = None
    rfm_score: Optional[float] = Field(None, ge=0, le=1)
    preferences_json: Dict[str, Any]

class EpisodicMemory(Memory):
    episode_id: str
    scenario: str
    action_sequence_json: List[Dict[str, Any]]
    outcome_score: float = Field(ge=0, le=1)
    notes: Optional[str] = None

class SemanticTriple(BaseModel):
    subject: str
    predicate: str
    object: str
    weight: float = Field(ge=0.1, le=1.0)
    source: str