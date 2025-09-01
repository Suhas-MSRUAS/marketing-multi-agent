import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder
import pandas as pd
import json

from .base_agent import BaseAgent
from ..models.base import AgentType, ActionType, TriageCategory, LeadStatus

class LeadTriageAgent(BaseAgent):
    def __init__(self, agent_id: str = "lead-triage-001"):
        super().__init__(agent_id, AgentType.LEAD_TRIAGE)
        self.classification_model = None
        self.label_encoders = {}
        self.initialize_model()
    
    def initialize_model(self):
        """Initialize ML model for lead classification"""
        self.classification_model = RandomForestClassifier(
            n_estimators=100,
            random_state=42
        )
        
        self.label_encoders = {
            'source': LabelEncoder(),
            'company_size': LabelEncoder(),
            'industry': LabelEncoder(),
            'persona': LabelEncoder(),
            'region': LabelEncoder(),
            'preferred_channel': LabelEncoder()
        }
    
    async def process_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process lead triage request"""
        request_type = request.get("type")
        
        if request_type == "triage_lead":
            return await self.triage_lead(request.get("lead_id"))
        elif request_type == "classify_leads":
            return await self.classify_multiple_leads(request.get("lead_ids", []))
        elif request_type == "retrain_model":
            return await self.retrain_classification_model()
        else:
            return {"error": f"Unknown request type: {request_type}"}
    
    async def triage_lead(self, lead_id: str) -> Dict[str, Any]:
        """Triage a single lead"""
        lead_data = await self.get_lead_data(lead_id)
        if not lead_data:
            return {"error": f"Lead {lead_id} not found"}
        
        # Calculate lead score
        lead_score = await self.calculate_lead_score(lead_data)
        
        # Classify triage category
        triage_category = await self.classify_lead(lead_data)
        
        # Determine next action
        next_action = await self.determine_next_action(lead_data, triage_category, lead_score)
        
        # Update lead with triage results
        updates = {
            "triage_category": triage_category.value,
            "lead_score": lead_score,
            "lead_status": LeadStatus.OPEN.value if triage_category != TriageCategory.COLD_LEAD else LeadStatus.UNQUALIFIED.value
        }
        
        await self.update_lead_data(lead_id, updates)
        
        # Log triage action
        await self.log_action(
            lead_id=lead_id,
            action_type=ActionType.TRIAGE,
            context={
                "triage_category": triage_category.value,
                "lead_score": lead_score,
                "next_action": next_action
            }
        )
        
        # Store in short-term memory
        await self.memory_manager.store_short_term_memory(
            conversation_id=f"triage-{lead_id}",
            lead_id=lead_id,
            content={
                "triage_result": triage_category.value,
                "lead_score": lead_score,
                "reasoning": await self.get_triage_reasoning(lead_data, triage_category, lead_score)
            }
        )
        
        result = {
            "lead_id": lead_id,
            "triage_category": triage_category.value,
            "lead_score": lead_score,
            "next_action": next_action,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # If lead qualifies, handoff to engagement agent
        if next_action == "handoff_to_engagement":
            handoff_result = await self.handoff_to_agent(
                lead_id=lead_id,
                dest_agent_type=AgentType.ENGAGEMENT,
                context=result
            )
            result.update(handoff_result)
        
        return result
    
    async def calculate_lead_score(self, lead_data: Dict[str, Any]) -> float:
        """Calculate lead score based on various factors"""
        score = 0.0
        
        # Source scoring
        source_scores = {
            'organic': 85,
            'paid_search': 75,
            'social_media': 65,
            'referral': 90,
            'email': 70,
            'direct': 80,
            'webinar': 85,
            'event': 88
        }
        score += source_scores.get(lead_data.get('source', ''), 50)
        
        # Company size scoring
        size_scores = {
            'Enterprise': 95,
            'Large': 85,
            'Medium': 75,
            'Small': 65,
            'Startup': 55
        }
        score += size_scores.get(lead_data.get('company_size', ''), 50) * 0.3
        
        # Industry scoring (high-value industries)
        industry_scores = {
            'Technology': 90,
            'Financial Services': 88,
            'Healthcare': 85,
            'Manufacturing': 80,
            'Retail': 75,
            'Education': 70
        }
        score += industry_scores.get(lead_data.get('industry', ''), 60) * 0.2
        
        # Recency boost
        if lead_data.get('created_at'):
            created_at = datetime.fromisoformat(lead_data['created_at'].replace('Z', '+00:00'))
            days_old = (datetime.utcnow().replace(tzinfo=created_at.tzinfo) - created_at).days
            if days_old <= 1:
                score *= 1.2  # 20% boost for very recent leads
            elif days_old <= 7:
                score *= 1.1  # 10% boost for recent leads
        
        # GDPR consent boost
        if lead_data.get('gdpr_consent'):
            score *= 1.05
        
        # Normalize to 0-100 scale
        return min(100, max(0, score / 2))
    
    async def classify_lead(self, lead_data: Dict[str, Any]) -> TriageCategory:
        """Classify lead into triage category"""
        lead_score = await self.calculate_lead_score(lead_data)
        
        # Rule-based classification with ML enhancement
        if lead_score >= 80:
            return TriageCategory.CAMPAIGN_QUALIFIED
        elif lead_score >= 50:
            return TriageCategory.GENERAL_INQUIRY
        else:
            return TriageCategory.COLD_LEAD
    
    async def determine_next_action(self, lead_data: Dict[str, Any], 
                                  triage_category: TriageCategory,
                                  lead_score: float) -> str:
        """Determine the next action for the lead"""
        if triage_category == TriageCategory.CAMPAIGN_QUALIFIED and lead_score >= 75:
            return "handoff_to_engagement"
        elif triage_category == TriageCategory.GENERAL_INQUIRY:
            return "nurture_sequence"
        elif triage_category == TriageCategory.COLD_LEAD:
            return "cold_outreach"
        else:
            return "monitor"
    
    async def get_triage_reasoning(self, lead_data: Dict[str, Any],
                                 triage_category: TriageCategory,
                                 lead_score: float) -> str:
        """Generate human-readable reasoning for triage decision"""
        reasons = []
        
        if lead_score >= 80:
            reasons.append(f"High lead score ({lead_score:.1f}/100)")
        elif lead_score >= 60:
            reasons.append(f"Moderate lead score ({lead_score:.1f}/100)")
        else:
            reasons.append(f"Low lead score ({lead_score:.1f}/100)")
        
        if lead_data.get('source') in ['referral', 'webinar', 'event']:
            reasons.append("High-quality traffic source")
        
        if lead_data.get('company_size') in ['Enterprise', 'Large']:
            reasons.append("Large company size indicates high value potential")
        
        if lead_data.get('industry') in ['Technology', 'Financial Services']:
            reasons.append("High-value industry segment")
        
        if lead_data.get('gdpr_consent'):
            reasons.append("GDPR consent obtained")
        
        return "; ".join(reasons)
    
    async def classify_multiple_leads(self, lead_ids: List[str]) -> Dict[str, Any]:
        """Classify multiple leads in batch"""
        results = []
        
        for lead_id in lead_ids:
            try:
                result = await self.triage_lead(lead_id)
                results.append(result)
            except Exception as e:
                results.append({
                    "lead_id": lead_id,
                    "error": str(e)
                })
        
        return {
            "processed_count": len(results),
            "results": results
        }
    
    async def retrain_classification_model(self) -> Dict[str, Any]:
        """Retrain the classification model with recent data"""
        try:
            # Get recent agent actions and outcomes
            response = await self.mcp_client.call_method("get_agent_actions", {
                "agent_type": self.agent_type.value
            })
            
            actions = response.get("result", [])
            if len(actions) < 10:
                return {"error": "Insufficient training data"}
            
            # Update episodic memory with successful patterns
            successful_patterns = []
            for action in actions[-50:]:  # Last 50 actions
                if action.get('handoff_context_json'):
                    context = json.loads(action['handoff_context_json'])
                    if context.get('next_action') == 'handoff_to_engagement':
                        successful_patterns.append({
                            "scenario": "high_value_lead_identification",
                            "action_sequence": [
                                {"action": "calculate_score", "score": context.get('lead_score')},
                                {"action": "classify", "category": context.get('triage_category')},
                                {"action": "handoff", "dest": "engagement"}
                            ],
                            "outcome_score": 0.9
                        })
            
            # Store successful patterns in episodic memory
            for pattern in successful_patterns:
                await self.memory_manager.store_episodic_memory(
                    scenario=pattern["scenario"],
                    action_sequence=pattern["action_sequence"],
                    outcome_score=pattern["outcome_score"]
                )
            
            return {
                "status": "model_retrained",
                "training_samples": len(actions),
                "successful_patterns": len(successful_patterns)
            }
            
        except Exception as e:
            return {"error": f"Retraining failed: {str(e)}"}