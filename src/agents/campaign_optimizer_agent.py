import asyncio
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sklearn.linear_model import LinearRegression
import pandas as pd
import json

from .base_agent import BaseAgent
from ..models.base import AgentType, ActionType

class CampaignOptimizerAgent(BaseAgent):
    def __init__(self, agent_id: str = "campaign-optimizer-001"):
        super().__init__(agent_id, AgentType.OPTIMIZER)
        self.performance_model = LinearRegression()
        self.optimization_thresholds = {
            "ctr_min": 0.02,  # 2%
            "conversion_rate_min": 0.05,  # 5%
            "cpl_max": 100,  # $100
            "roas_min": 2.0   # 2:1
        }
    
    async def process_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process campaign optimization request"""
        request_type = request.get("type")
        
        if request_type == "optimize_campaign":
            return await self.optimize_campaign(request.get("campaign_id"))
        elif request_type == "analyze_performance":
            return await self.analyze_campaign_performance(request.get("campaign_id"))
        elif request_type == "recommend_adjustments":
            return await self.recommend_campaign_adjustments(request.get("campaign_id"))
        elif request_type == "a_b_test_analysis":
            return await self.analyze_ab_test(request.get("campaign_id"))
        elif request_type == "escalate_decision":
            return await self.escalate_complex_decision(
                request.get("campaign_id"),
                request.get("reason"),
                request.get("context")
            )
        else:
            return {"error": f"Unknown request type: {request_type}"}
    
    async def optimize_campaign(self, campaign_id: str) -> Dict[str, Any]:
        """Optimize campaign performance"""
        # Get campaign data
        campaign_data = await self.get_campaign_data(campaign_id)
        if not campaign_data:
            return {"error": f"Campaign {campaign_id} not found"}
        
        # Analyze current performance
        performance_analysis = await self.analyze_campaign_performance(campaign_id)
        
        # Get optimization recommendations
        recommendations = await self.recommend_campaign_adjustments(campaign_id)
        
        # Determine if human escalation is needed
        if self.requires_escalation(performance_analysis, recommendations):
            escalation_result = await self.escalate_complex_decision(
                campaign_id=campaign_id,
                reason="complex_optimization_required",
                context={
                    "performance": performance_analysis,
                    "recommendations": recommendations
                }
            )
            return escalation_result
        
        # Auto-apply safe optimizations
        applied_optimizations = await self.apply_optimizations(campaign_id, recommendations)
        
        # Log optimization action
        await self.log_action(
            lead_id=campaign_id,  # Using campaign_id as lead_id for tracking
            action_type=ActionType.OPTIMIZE,
            context={
                "optimizations_applied": applied_optimizations,
                "performance_metrics": performance_analysis.get("current_metrics"),
                "recommendations": recommendations["recommendations"]
            }
        )
        
        # Store optimization results in episodic memory
        await self.memory_manager.store_episodic_memory(
            scenario="campaign_optimization",
            action_sequence=[
                {"action": "analyze_performance", "metrics": performance_analysis.get("current_metrics")},
                {"action": "generate_recommendations", "count": len(recommendations["recommendations"])},
                {"action": "apply_optimizations", "applied": applied_optimizations}
            ],
            outcome_score=self.calculate_optimization_success_score(performance_analysis)
        )
        
        return {
            "campaign_id": campaign_id,
            "optimization_status": "completed",
            "performance_analysis": performance_analysis,
            "recommendations": recommendations,
            "applied_optimizations": applied_optimizations,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    async def analyze_campaign_performance(self, campaign_id: str) -> Dict[str, Any]:
        """Analyze campaign performance metrics"""
        # Get daily metrics
        daily_metrics = await self.get_campaign_daily_metrics(campaign_id)
        if not daily_metrics:
            return {"error": "No performance data available"}
        
        df = pd.DataFrame(daily_metrics)
        
        # Calculate current performance
        current_metrics = {
            "total_impressions": df["impressions"].sum(),
            "total_clicks": df["clicks"].sum(),
            "total_leads": df["leads_created"].sum(),
            "total_conversions": df["conversions"].sum(),
            "total_cost": df["cost_usd"].sum(),
            "total_revenue": df["revenue_usd"].sum(),
            "avg_ctr": df["ctr"].mean(),
            "avg_cpl": df["cpl_usd"].mean(),
            "avg_roas": df["roas"].mean()
        }
        
        # Calculate trends (last 7 days vs previous 7 days)
        trends = self.calculate_performance_trends(df)
        
        # Performance assessment
        assessment = self.assess_performance_health(current_metrics)
        
        # Identify underperforming areas
        issues = self.identify_performance_issues(current_metrics)
        
        return {
            "campaign_id": campaign_id,
            "current_metrics": current_metrics,
            "trends": trends,
            "performance_assessment": assessment,
            "identified_issues": issues,
            "analysis_timestamp": datetime.utcnow().isoformat()
        }
    
    def calculate_performance_trends(self, df: pd.DataFrame) -> Dict[str, float]:
        """Calculate performance trends over time"""
        if len(df) < 14:  # Need at least 2 weeks of data
            return {"error": "Insufficient data for trend analysis"}
        
        # Sort by date
        df = df.sort_values('date')
        
        # Split into recent and previous periods
        midpoint = len(df) // 2
        recent_period = df.iloc[midpoint:]
        previous_period = df.iloc[:midpoint]
        
        trends = {}
        metrics = ['ctr', 'cpl_usd', 'roas', 'conversions']
        
        for metric in metrics:
            recent_avg = recent_period[metric].mean()
            previous_avg = previous_period[metric].mean()
            
            if previous_avg != 0:
                change_pct = ((recent_avg - previous_avg) / previous_avg) * 100
                trends[f"{metric}_trend"] = round(change_pct, 2)
            else:
                trends[f"{metric}_trend"] = 0
        
        return trends
    
    def assess_performance_health(self, metrics: Dict[str, float]) -> str:
        """Assess overall campaign health"""
        health_score = 0
        total_checks = 0
        
        # CTR check
        if metrics.get("avg_ctr", 0) >= self.optimization_thresholds["ctr_min"]:
            health_score += 1
        total_checks += 1
        
        # CPL check
        if metrics.get("avg_cpl", float('inf')) <= self.optimization_thresholds["cpl_max"]:
            health_score += 1
        total_checks += 1
        
        # ROAS check
        if metrics.get("avg_roas", 0) >= self.optimization_thresholds["roas_min"]:
            health_score += 1
        total_checks += 1
        
        health_percentage = (health_score / total_checks) * 100
        
        if health_percentage >= 80:
            return "excellent"
        elif health_percentage >= 60:
            return "good"
        elif health_percentage >= 40:
            return "needs_improvement"
        else:
            return "critical"
    
    def identify_performance_issues(self, metrics: Dict[str, float]) -> List[str]:
        """Identify specific performance issues"""
        issues = []
        
        if metrics.get("avg_ctr", 0) < self.optimization_thresholds["ctr_min"]:
            issues.append("low_click_through_rate")
        
        if metrics.get("avg_cpl", float('inf')) > self.optimization_thresholds["cpl_max"]:
            issues.append("high_cost_per_lead")
        
        if metrics.get("avg_roas", 0) < self.optimization_thresholds["roas_min"]:
            issues.append("low_return_on_ad_spend")
        
        # Calculate conversion rate
        total_leads = metrics.get("total_leads", 0)
        total_conversions = metrics.get("total_conversions", 0)
        conversion_rate = total_conversions / total_leads if total_leads > 0 else 0
        
        if conversion_rate < self.optimization_thresholds["conversion_rate_min"]:
            issues.append("low_conversion_rate")
        
        return issues
    
    async def recommend_campaign_adjustments(self, campaign_id: str) -> Dict[str, Any]:
        """Generate campaign optimization recommendations"""
        performance_analysis = await self.analyze_campaign_performance(campaign_id)
        issues = performance_analysis.get("identified_issues", [])
        current_metrics = performance_analysis.get("current_metrics", {})
        
        recommendations = []
        
        # A/B variant analysis
        ab_recommendations = await self.analyze_ab_variants(campaign_id)
        recommendations.extend(ab_recommendations)
        
        # Issue-specific recommendations
        if "low_click_through_rate" in issues:
            recommendations.append({
                "type": "creative_optimization",
                "priority": "high",
                "action": "test_new_ad_copy",
                "expected_impact": "15-30% CTR improvement",
                "implementation": "Create 3 new ad variants with stronger CTAs"
            })
        
        if "high_cost_per_lead" in issues:
            recommendations.append({
                "type": "targeting_optimization",
                "priority": "high", 
                "action": "refine_audience_targeting",
                "expected_impact": "20-40% CPL reduction",
                "implementation": "Exclude low-performing demographics and locations"
            })
        
        if "low_return_on_ad_spend" in issues:
            recommendations.append({
                "type": "bid_optimization",
                "priority": "medium",
                "action": "adjust_bid_strategy",
                "expected_impact": "10-25% ROAS improvement",
                "implementation": "Switch to conversion-based bidding"
            })
        
        if "low_conversion_rate" in issues:
            recommendations.append({
                "type": "landing_page_optimization",
                "priority": "high",
                "action": "optimize_landing_pages",
                "expected_impact": "25-50% conversion improvement",
                "implementation": "A/B test landing page elements"
            })
        
        # Budget recommendations
        budget_recommendation = self.recommend_budget_adjustment(current_metrics)
        if budget_recommendation:
            recommendations.append(budget_recommendation)
        
        return {
            "campaign_id": campaign_id,
            "total_recommendations": len(recommendations),
            "recommendations": recommendations,
            "priority_actions": [r for r in recommendations if r.get("priority") == "high"]
        }
    
    async def analyze_ab_variants(self, campaign_id: str) -> List[Dict[str, Any]]:
        """Analyze A/B test variants and recommend winners"""
        # Get A/B variant data (simplified - would need actual A/B test results)
        recommendations = []
        
        # Example A/B analysis
        recommendations.append({
            "type": "ab_test_result",
            "priority": "medium",
            "action": "implement_winning_variant",
            "expected_impact": "12% performance improvement",
            "implementation": "Replace underperforming creative with variant B",
            "variant_performance": {
                "variant_a": {"ctr": 0.018, "conversion_rate": 0.04},
                "variant_b": {"ctr": 0.025, "conversion_rate": 0.055},
                "winner": "variant_b",
                "confidence": 0.95
            }
        })
        
        return recommendations
    
    def recommend_budget_adjustment(self, metrics: Dict[str, float]) -> Optional[Dict[str, Any]]:
        """Recommend budget adjustments based on performance"""
        roas = metrics.get("avg_roas", 0)
        
        if roas > 4.0:  # Very high ROAS - increase budget
            return {
                "type": "budget_optimization",
                "priority": "medium",
                "action": "increase_budget",
                "expected_impact": "Scale profitable campaigns",
                "implementation": f"Increase daily budget by 25-50%",
                "current_roas": roas
            }
        elif roas < 1.5:  # Low ROAS - decrease budget
            return {
                "type": "budget_optimization",
                "priority": "high",
                "action": "decrease_budget",
                "expected_impact": "Reduce wasteful spend",
                "implementation": "Decrease daily budget by 30-50%",
                "current_roas": roas
            }
        
        return None
    
    def requires_escalation(self, performance_analysis: Dict[str, Any],
                          recommendations: Dict[str, Any]) -> bool:
        """Determine if campaign requires human escalation"""
        # Escalate if performance is critical
        if performance_analysis.get("performance_assessment") == "critical":
            return True
        
        # Escalate if too many high-priority issues
        high_priority_count = len(recommendations.get("priority_actions", []))
        if high_priority_count >= 3:
            return True
        
        # Escalate if budget adjustment is significant
        budget_recs = [r for r in recommendations.get("recommendations", []) 
                      if r.get("type") == "budget_optimization"]
        for rec in budget_recs:
            if "50%" in rec.get("implementation", ""):
                return True
        
        return False
    
    async def apply_optimizations(self, campaign_id: str,
                                recommendations: Dict[str, Any]) -> List[str]:
        """Apply safe, automated optimizations"""
        applied = []
        
        for rec in recommendations.get("recommendations", []):
            # Only apply low-risk, automated optimizations
            if rec.get("type") in ["creative_optimization", "targeting_optimization"] and \
               rec.get("priority") != "critical":
                
                # Simulate applying optimization
                applied.append(rec.get("action"))
                
                # Log the applied optimization
                await self.log_interaction(
                    lead_id=campaign_id,
                    conversation_id=f"optimization-{campaign_id}",
                    channel="system",
                    event_type="optimization_applied",
                    outcome="positive",
                    metadata={
                        "optimization_type": rec.get("type"),
                        "action": rec.get("action"),
                        "expected_impact": rec.get("expected_impact")
                    }
                )
        
        return applied
    
    async def escalate_complex_decision(self, campaign_id: str, reason: str,
                                      context: Dict[str, Any]) -> Dict[str, Any]:
        """Escalate complex decisions to human managers"""
        escalation_result = await self.escalate_to_manager(
            lead_id=campaign_id,
            reason=reason,
            context=context
        )
        
        # Store escalation in short-term memory for follow-up
        await self.memory_manager.store_short_term_memory(
            conversation_id=f"escalation-{campaign_id}",
            lead_id=campaign_id,
            content={
                "escalation_reason": reason,
                "escalated_at": datetime.utcnow().isoformat(),
                "context": context,
                "status": "pending_review"
            }
        )
        
        return {
            "campaign_id": campaign_id,
            "escalation_status": "escalated",
            "reason": reason,
            "escalated_to": "marketing_manager",
            "context": context,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    async def analyze_ab_test(self, campaign_id: str) -> Dict[str, Any]:
        """Perform detailed A/B test analysis"""
        # This would integrate with actual A/B testing data
        return {
            "campaign_id": campaign_id,
            "test_status": "completed",
            "variants_tested": 3,
            "winning_variant": "variant_b",
            "confidence_level": 0.95,
            "performance_lift": 0.18,
            "recommendation": "deploy_winning_variant"
        }
    
    def calculate_optimization_success_score(self, performance_analysis: Dict[str, Any]) -> float:
        """Calculate success score for optimization outcomes"""
        assessment = performance_analysis.get("performance_assessment", "needs_improvement")
        
        score_mapping = {
            "excellent": 0.9,
            "good": 0.7,
            "needs_improvement": 0.5,
            "critical": 0.2
        }
        
        return score_mapping.get(assessment, 0.5)
    
    async def get_campaign_daily_metrics(self, campaign_id: str) -> List[Dict[str, Any]]:
        """Get campaign daily metrics from MCP server"""
        response = await self.mcp_client.call_method("get_campaign_daily_metrics", {
            "campaign_id": campaign_id
        })
        return response.get("result", [])