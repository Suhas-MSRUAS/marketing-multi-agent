import asyncio
import json
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import numpy as np

from .base_agent import BaseAgent
from ..models.base import AgentType, ActionType, LeadStatus

class EngagementAgent(BaseAgent):
    def __init__(self, agent_id: str = "engagement-001"):
        super().__init__(agent_id, AgentType.ENGAGEMENT)
        self.outreach_templates = self.initialize_templates()
        self.channel_preferences = {}
    
    def initialize_templates(self) -> Dict[str, Dict[str, str]]:
        """Initialize outreach templates for different scenarios"""
        return {
            "welcome_sequence": {
                "email": "Welcome {name}! Thanks for your interest in our solution. Based on your {industry} background, I'd love to show you how we can help with {pain_point}.",
                "sms": "Hi {name}, thanks for downloading our guide! Quick question - what's your biggest challenge with {topic}?",
                "social": "Thanks for connecting, {name}! Noticed you work in {industry} - we help companies like yours achieve {benefit}."
            },
            "nurture_sequence": {
                "email": "Hi {name}, following up on your interest. Here's a case study from {similar_company} that achieved {result}.",
                "sms": "Hi {name}, saw you checked out our pricing page. Any questions I can answer?",
                "social": "Hope you found our recent content valuable, {name}! What resonated most with your {role} responsibilities?"
            },
            "re_engagement": {
                "email": "Hi {name}, it's been a while! We've just launched {new_feature} that specifically addresses {pain_point}.",
                "sms": "Hi {name}, quick update - we now offer {solution} for {industry} companies. Worth a chat?",
                "social": "Hi {name}, thought you'd be interested in this new {content_type} about {topic}."
            }
        }
    
    async def process_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process engagement request"""
        request_type = request.get("type")
        
        if request_type == "engage_lead":
            return await self.engage_lead(request.get("lead_id"))
        elif request_type == "send_outreach":
            return await self.send_outreach(
                request.get("lead_id"),
                request.get("channel"),
                request.get("template_type"),
                request.get("custom_params", {})
            )
        elif request_type == "schedule_followup":
            return await self.schedule_followup(
                request.get("lead_id"),
                request.get("delay_hours", 24)
            )
        elif request_type == "handle_response":
            return await self.handle_lead_response(
                request.get("lead_id"),
                request.get("response_data")
            )
        else:
            return {"error": f"Unknown request type: {request_type}"}
    
    async def engage_lead(self, lead_id: str) -> Dict[str, Any]:
        """Start engagement sequence for a lead"""
        lead_data = await self.get_lead_data(lead_id)
        if not lead_data:
            return {"error": f"Lead {lead_id} not found"}
        
        # Get lead's interaction history
        interactions = await self.get_lead_interactions(lead_id)
        
        # Determine engagement strategy
        strategy = await self.determine_engagement_strategy(lead_data, interactions)
        
        # Personalize outreach
        personalized_content = await self.personalize_outreach(lead_data, strategy)
        
        # Select optimal channel and timing
        channel, timing = await self.optimize_channel_and_timing(lead_data, interactions)
        
        # Send initial outreach
        outreach_result = await self.send_outreach(
            lead_id=lead_id,
            channel=channel,
            template_type=strategy["template_type"],
            custom_params=personalized_content
        )
        
        # Schedule follow-up
        followup_result = await self.schedule_followup(lead_id, strategy["followup_delay"])
        
        # Update long-term memory with engagement preferences
        await self.memory_manager.store_long_term_memory(
            lead_id=lead_id,
            content={
                "preferred_channel": channel,
                "engagement_strategy": strategy["name"],
                "response_rate": await self.calculate_response_rate(lead_id),
                "last_engagement": datetime.utcnow().isoformat()
            }
        )
        
        # Log engagement action
        await self.log_action(
            lead_id=lead_id,
            action_type=ActionType.OUTREACH,
            context={
                "strategy": strategy["name"],
                "channel": channel,
                "template_type": strategy["template_type"],
                "timing": timing
            }
        )
        
        return {
            "lead_id": lead_id,
            "engagement_strategy": strategy["name"],
            "channel": channel,
            "outreach_result": outreach_result,
            "followup_scheduled": followup_result,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    async def determine_engagement_strategy(self, lead_data: Dict[str, Any],
                                          interactions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Determine the best engagement strategy for a lead"""
        lead_score = lead_data.get("lead_score", 0)
        triage_category = lead_data.get("triage_category")
        
        # Check if lead has been engaged before
        previous_engagements = len([i for i in interactions if i.get("agent_id") == self.agent_id])
        
        if previous_engagements == 0:
            # First-time engagement
            if lead_score >= 80:
                return {
                    "name": "high_value_welcome",
                    "template_type": "welcome_sequence",
                    "followup_delay": 24
                }
            else:
                return {
                    "name": "standard_welcome",
                    "template_type": "welcome_sequence",
                    "followup_delay": 48
                }
        elif previous_engagements <= 3:
            # Nurturing phase
            return {
                "name": "nurture_sequence",
                "template_type": "nurture_sequence",
                "followup_delay": 72
            }
        else:
            # Re-engagement
            return {
                "name": "re_engagement",
                "template_type": "re_engagement",
                "followup_delay": 168  # 1 week
            }
    
    async def personalize_outreach(self, lead_data: Dict[str, Any],
                                 strategy: Dict[str, Any]) -> Dict[str, Any]:
        """Create personalized content for outreach"""
        # Extract lead information
        name = lead_data.get("email", "there").split("@")[0].title()
        industry = lead_data.get("industry", "your industry")
        company_size = lead_data.get("company_size", "")
        persona = lead_data.get("persona", "professional")
        
        # Get campaign context if available
        campaign_data = None
        if lead_data.get("campaign_id"):
            campaign_data = await self.get_campaign_data(lead_data["campaign_id"])
        
        # Personalization parameters
        params = {
            "name": name,
            "industry": industry,
            "company_size": company_size,
            "persona": persona,
            "pain_point": self.get_industry_pain_point(industry),
            "benefit": self.get_industry_benefit(industry),
            "similar_company": self.get_similar_company(industry, company_size),
            "result": self.get_typical_result(industry),
            "new_feature": "AI-powered analytics",
            "solution": self.get_industry_solution(industry),
            "topic": campaign_data.get("name", "our solution") if campaign_data else "our solution",
            "role": persona,
            "content_type": "whitepaper"
        }
        
        return params
    
    def get_industry_pain_point(self, industry: str) -> str:
        """Get common pain points for industry"""
        pain_points = {
            "Technology": "scaling technical operations",
            "Financial Services": "regulatory compliance and security",
            "Healthcare": "patient data management",
            "Manufacturing": "supply chain optimization",
            "Retail": "customer experience personalization",
            "Education": "student engagement and outcomes"
        }
        return pain_points.get(industry, "operational efficiency")
    
    def get_industry_benefit(self, industry: str) -> str:
        """Get key benefits for industry"""
        benefits = {
            "Technology": "30% faster deployment times",
            "Financial Services": "99.9% compliance accuracy",
            "Healthcare": "40% improved patient satisfaction",
            "Manufacturing": "25% cost reduction",
            "Retail": "35% increase in conversion rates",
            "Education": "50% better student outcomes"
        }
        return benefits.get(industry, "significant ROI improvements")
    
    def get_similar_company(self, industry: str, company_size: str) -> str:
        """Get example similar company"""
        if company_size == "Enterprise":
            return f"leading {industry.lower()} enterprise"
        elif company_size == "Large":
            return f"major {industry.lower()} company"
        else:
            return f"growing {industry.lower()} business"
    
    def get_typical_result(self, industry: str) -> str:
        """Get typical results for industry"""
        results = {
            "Technology": "50% reduction in deployment time",
            "Financial Services": "Zero compliance violations",
            "Healthcare": "30% improvement in patient outcomes",
            "Manufacturing": "20% cost savings",
            "Retail": "40% boost in sales",
            "Education": "60% increase in engagement"
        }
        return results.get(industry, "substantial improvements")
    
    def get_industry_solution(self, industry: str) -> str:
        """Get industry-specific solution"""
        solutions = {
            "Technology": "DevOps automation",
            "Financial Services": "compliance management",
            "Healthcare": "patient analytics",
            "Manufacturing": "predictive maintenance",
            "Retail": "personalization engine",
            "Education": "learning analytics"
        }
        return solutions.get(industry, "business intelligence")
    
    async def optimize_channel_and_timing(self, lead_data: Dict[str, Any],
                                        interactions: List[Dict[str, Any]]) -> tuple:
        """Optimize channel selection and timing"""
        preferred_channel = lead_data.get("preferred_channel", "email")
        
        # Analyze past interaction success by channel
        channel_performance = {}
        for interaction in interactions:
            channel = interaction.get("channel")
            outcome = interaction.get("outcome")
            if channel not in channel_performance:
                channel_performance[channel] = {"total": 0, "positive": 0}
            channel_performance[channel]["total"] += 1
            if outcome in ["positive", "callback_requested"]:
                channel_performance[channel]["positive"] += 1
        
        # Calculate success rates
        best_channel = preferred_channel
        best_rate = 0
        for channel, stats in channel_performance.items():
            if stats["total"] > 0:
                rate = stats["positive"] / stats["total"]
                if rate > best_rate:
                    best_rate = rate
                    best_channel = channel
        
        # Optimize timing (simplified - could use ML for better predictions)
        optimal_timing = "morning"  # Default
        if lead_data.get("persona") == "executive":
            optimal_timing = "early_morning"
        elif lead_data.get("industry") == "Technology":
            optimal_timing = "afternoon"
        
        return best_channel, optimal_timing
    
    async def send_outreach(self, lead_id: str, channel: str, template_type: str,
                           custom_params: Dict[str, Any]) -> Dict[str, Any]:
        """Send outreach message"""
        template = self.outreach_templates.get(template_type, {}).get(channel, "")
        if not template:
            return {"error": f"Template not found: {template_type}/{channel}"}
        
        # Format message with personalization
        message = template.format(**custom_params)
        
        # Log interaction
        interaction_id = await self.log_interaction(
            lead_id=lead_id,
            conversation_id=f"engagement-{lead_id}",
            channel=channel,
            event_type=f"{channel}_sent",
            metadata={
                "template_type": template_type,
                "message_length": len(message),
                "personalization_params": list(custom_params.keys())
            }
        )
        
        return {
            "status": "sent",
            "interaction_id": interaction_id,
            "channel": channel,
            "message": message,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    async def schedule_followup(self, lead_id: str, delay_hours: int) -> Dict[str, Any]:
        """Schedule follow-up engagement"""
        followup_time = datetime.utcnow() + timedelta(hours=delay_hours)
        
        # Store follow-up in short-term memory
        await self.memory_manager.store_short_term_memory(
            conversation_id=f"followup-{lead_id}",
            lead_id=lead_id,
            content={
                "followup_scheduled": followup_time.isoformat(),
                "agent_id": self.agent_id,
                "action": "send_followup"
            },
            expires_at=followup_time
        )
        
        return {
            "status": "scheduled",
            "followup_time": followup_time.isoformat(),
            "delay_hours": delay_hours
        }
    
    async def handle_lead_response(self, lead_id: str, response_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle response from lead"""
        response_type = response_data.get("type")  # open, click, reply, unsubscribe
        sentiment = response_data.get("sentiment", "neutral")  # positive, negative, neutral
        
        # Update lead engagement metrics
        await self.update_engagement_metrics(lead_id, response_type, sentiment)
        
        # Determine next action based on response
        if response_type == "reply" and sentiment == "positive":
            # High-value response - potentially handoff to optimization or escalate
            if response_data.get("intent") == "demo_request":
                return await self.handoff_to_agent(
                    lead_id=lead_id,
                    dest_agent_type=AgentType.OPTIMIZER,
                    context={
                        "reason": "demo_requested",
                        "response_data": response_data
                    }
                )
        elif response_type == "unsubscribe":
            # Update lead status
            await self.update_lead_data(lead_id, {"lead_status": LeadStatus.UNQUALIFIED.value})
        
        # Log the response handling
        await self.log_action(
            lead_id=lead_id,
            action_type=ActionType.OUTREACH,
            context={
                "response_type": response_type,
                "sentiment": sentiment,
                "handled_at": datetime.utcnow().isoformat()
            }
        )
        
        return {
            "status": "response_handled",
            "response_type": response_type,
            "sentiment": sentiment,
            "next_action": "continue_nurturing"
        }
    
    async def get_lead_interactions(self, lead_id: str) -> List[Dict[str, Any]]:
        """Get interaction history for a lead"""
        response = await self.mcp_client.call_method("get_interactions", {"lead_id": lead_id})
        return response.get("result", [])
    
    async def calculate_response_rate(self, lead_id: str) -> float:
        """Calculate response rate for a lead"""
        interactions = await self.get_lead_interactions(lead_id)
        if not interactions:
            return 0.0
        
        sent_count = len([i for i in interactions if "sent" in i.get("event_type", "")])
        response_count = len([i for i in interactions if i.get("outcome") in ["positive", "callback_requested"]])
        
        return response_count / sent_count if sent_count > 0 else 0.0
    
    async def update_engagement_metrics(self, lead_id: str, response_type: str, sentiment: str):
        """Update engagement metrics in long-term memory"""
        current_memory = await self.memory_manager.get_long_term_memory(lead_id)
        
        engagement_stats = current_memory.get("engagement_stats", {
            "total_sent": 0,
            "total_opened": 0,
            "total_clicked": 0,
            "total_replied": 0,
            "sentiment_scores": []
        })
        
        if response_type == "open":
            engagement_stats["total_opened"] += 1
        elif response_type == "click":
            engagement_stats["total_clicked"] += 1
        elif response_type == "reply":
            engagement_stats["total_replied"] += 1
            
        # Track sentiment
        sentiment_score = {"positive": 1, "neutral": 0, "negative": -1}.get(sentiment, 0)
        engagement_stats["sentiment_scores"].append(sentiment_score)
        
        # Keep only last 10 sentiment scores
        engagement_stats["sentiment_scores"] = engagement_stats["sentiment_scores"][-10:]
        
        await self.memory_manager.update_long_term_memory(lead_id, {
            "engagement_stats": engagement_stats
        })