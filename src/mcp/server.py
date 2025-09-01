import asyncio
import json
from typing import Dict, Any, List, Optional
from datetime import datetime
import pandas as pd
import os
from pathlib import Path

from ..config import settings
from ..models.base import Lead, Campaign, Interaction, AgentAction

class MCPServer:
    def __init__(self):
        self.dataset_path = Path(settings.DATASET_PATH)
        self.data_cache = {}
        self.load_datasets()
    
    def load_datasets(self):
        """Load all CSV datasets into memory for fast access"""
        csv_files = [
            'campaigns.csv', 'leads.csv', 'interactions.csv', 
            'agent_actions.csv', 'conversations.csv', 'conversions.csv',
            'campaign_daily.csv', 'ab_variants.csv', 'segments.csv',
            'memory_short_term.csv', 'memory_long_term.csv', 
            'memory_episodic.csv', 'semantic_kg_triples.csv',
            'mcp_jsonrpc_calls.csv', 'transport_websocket_sessions.csv',
            'transport_http_requests.csv', 'mcp_resource_access.csv',
            'security_auth_events.csv'
        ]
        
        for csv_file in csv_files:
            file_path = self.dataset_path / csv_file
            if file_path.exists():
                df = pd.read_csv(file_path)
                self.data_cache[csv_file.replace('.csv', '')] = df
                print(f"Loaded {csv_file}: {len(df)} records")
    
    async def get_leads(self, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Get leads with optional filtering"""
        df = self.data_cache.get('leads')
        if df is None:
            return []
        
        if filters:
            for key, value in filters.items():
                if key in df.columns:
                    df = df[df[key] == value]
        
        return df.to_dict('records')
    
    async def get_lead_by_id(self, lead_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific lead by ID"""
        df = self.data_cache.get('leads')
        if df is None:
            return None
        
        lead_df = df[df['lead_id'] == lead_id]
        if lead_df.empty:
            return None
        
        return lead_df.iloc[0].to_dict()
    
    async def update_lead(self, lead_id: str, updates: Dict[str, Any]) -> bool:
        """Update lead information"""
        df = self.data_cache.get('leads')
        if df is None:
            return False
        
        mask = df['lead_id'] == lead_id
        if not mask.any():
            return False
        
        for key, value in updates.items():
            if key in df.columns:
                df.loc[mask, key] = value
        
        return True
    
    async def get_campaigns(self, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Get campaigns with optional filtering"""
        df = self.data_cache.get('campaigns')
        if df is None:
            return []
        
        if filters:
            for key, value in filters.items():
                if key in df.columns:
                    df = df[df[key] == value]
        
        return df.to_dict('records')
    
    async def get_interactions(self, lead_id: Optional[str] = None, 
                             campaign_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get interactions for a lead or campaign"""
        df = self.data_cache.get('interactions')
        if df is None:
            return []
        
        if lead_id:
            df = df[df['lead_id'] == lead_id]
        
        if campaign_id:
            df = df[df['campaign_id'] == campaign_id]
        
        return df.to_dict('records')
    
    async def get_agent_actions(self, lead_id: Optional[str] = None,
                              agent_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get agent actions with filtering"""
        df = self.data_cache.get('agent_actions')
        if df is None:
            return []
        
        if lead_id:
            df = df[df['lead_id'] == lead_id]
        
        if agent_type:
            df = df[df['source_agent_type'] == agent_type]
        
        return df.to_dict('records')
    
    async def get_campaign_daily_metrics(self, campaign_id: str) -> List[Dict[str, Any]]:
        """Get daily metrics for a campaign"""
        df = self.data_cache.get('campaign_daily')
        if df is None:
            return []
        
        campaign_df = df[df['campaign_id'] == campaign_id]
        return campaign_df.to_dict('records')
    
    async def get_conversions(self, lead_id: Optional[str] = None,
                            campaign_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get conversion data"""
        df = self.data_cache.get('conversions')
        if df is None:
            return []
        
        if lead_id:
            df = df[df['lead_id'] == lead_id]
        
        if campaign_id:
            df = df[df['campaign_id'] == campaign_id]
        
        return df.to_dict('records')
    
    async def log_agent_action(self, action: Dict[str, Any]) -> bool:
        """Log a new agent action"""
        try:
            df = self.data_cache.get('agent_actions')
            if df is not None:
                new_row = pd.DataFrame([action])
                self.data_cache['agent_actions'] = pd.concat([df, new_row], ignore_index=True)
            return True
        except Exception as e:
            print(f"Error logging agent action: {e}")
            return False
    
    async def log_interaction(self, interaction: Dict[str, Any]) -> bool:
        """Log a new interaction"""
        try:
            df = self.data_cache.get('interactions')
            if df is not None:
                new_row = pd.DataFrame([interaction])
                self.data_cache['interactions'] = pd.concat([df, new_row], ignore_index=True)
            return True
        except Exception as e:
            print(f"Error logging interaction: {e}")
            return False

class MCPClient:
    def __init__(self, server_host: str = "localhost", server_port: int = 9000):
        self.server_host = server_host
        self.server_port = server_port
        self.server = MCPServer()
    
    async def call_method(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Make a JSON-RPC call to the MCP server"""
        try:
            if method == "get_leads":
                result = await self.server.get_leads(params.get('filters'))
            elif method == "get_lead_by_id":
                result = await self.server.get_lead_by_id(params.get('lead_id'))
            elif method == "update_lead":
                result = await self.server.update_lead(
                    params.get('lead_id'), 
                    params.get('updates')
                )
            elif method == "get_campaigns":
                result = await self.server.get_campaigns(params.get('filters'))
            elif method == "get_interactions":
                result = await self.server.get_interactions(
                    params.get('lead_id'), 
                    params.get('campaign_id')
                )
            elif method == "get_agent_actions":
                result = await self.server.get_agent_actions(
                    params.get('lead_id'),
                    params.get('agent_type')
                )
            elif method == "get_campaign_daily_metrics":
                result = await self.server.get_campaign_daily_metrics(
                    params.get('campaign_id')
                )
            elif method == "get_conversions":
                result = await self.server.get_conversions(
                    params.get('lead_id'),
                    params.get('campaign_id')
                )
            elif method == "log_agent_action":
                result = await self.server.log_agent_action(params.get('action'))
            elif method == "log_interaction":
                result = await self.server.log_interaction(params.get('interaction'))
            else:
                raise ValueError(f"Unknown method: {method}")
            
            return {
                "jsonrpc": "2.0",
                "result": result,
                "id": params.get('id', 1)
            }
        
        except Exception as e:
            return {
                "jsonrpc": "2.0",
                "error": {
                    "code": -32000,
                    "message": str(e)
                },
                "id": params.get('id', 1)
            }