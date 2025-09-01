import asyncio
import json
import redis
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from neo4j import GraphDatabase
import pandas as pd

from ..config import settings

class MemoryManager:
    def __init__(self):
        self.redis_client = None
        self.neo4j_driver = None
        self.initialize_connections()
    
    def initialize_connections(self):
        """Initialize Redis and Neo4j connections"""
        try:
            # Redis for short-term and long-term memory
            self.redis_client = redis.from_url(settings.REDIS_URL)
            
            # Neo4j for semantic knowledge graph
            self.neo4j_driver = GraphDatabase.driver(
                settings.NEO4J_URI,
                auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD)
            )
            
        except Exception as e:
            print(f"Memory connections failed, using in-memory fallback: {e}")
            self.memory_fallback = {
                "short_term": {},
                "long_term": {},
                "episodic": [],
                "semantic": []
            }
    
    # Short-term Memory (Redis with TTL)
    async def store_short_term_memory(self, conversation_id: str, lead_id: str,
                                    content: Dict[str, Any],
                                    expires_at: Optional[datetime] = None) -> str:
        """Store short-term memory with TTL"""
        memory_id = str(uuid.uuid4())
        
        if expires_at is None:
            expires_at = datetime.utcnow() + timedelta(seconds=settings.SHORT_TERM_MEMORY_TTL)
        
        memory_data = {
            "memory_id": memory_id,
            "conversation_id": conversation_id,
            "lead_id": lead_id,
            "content": content,
            "created_at": datetime.utcnow().isoformat(),
            "expires_at": expires_at.isoformat()
        }
        
        try:
            if self.redis_client:
                key = f"short_term:{conversation_id}:{memory_id}"
                ttl = int((expires_at - datetime.utcnow()).total_seconds())
                await asyncio.get_event_loop().run_in_executor(
                    None, 
                    lambda: self.redis_client.setex(key, ttl, json.dumps(memory_data))
                )
            else:
                # Fallback to in-memory storage
                self.memory_fallback["short_term"][memory_id] = memory_data
                
        except Exception as e:
            print(f"Short-term memory storage failed: {e}")
            
        return memory_id
    
    async def get_short_term_memory(self, conversation_id: str) -> List[Dict[str, Any]]:
        """Retrieve short-term memory for a conversation"""
        try:
            if self.redis_client:
                pattern = f"short_term:{conversation_id}:*"
                keys = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self.redis_client.keys(pattern)
                )
                
                memories = []
                for key in keys:
                    data = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda k=key: self.redis_client.get(k)
                    )
                    if data:
                        memories.append(json.loads(data))
                
                return memories
            else:
                # Fallback
                return [m for m in self.memory_fallback["short_term"].values()
                       if m.get("conversation_id") == conversation_id]
                
        except Exception as e:
            print(f"Short-term memory retrieval failed: {e}")
            return []
    
    # Long-term Memory (Redis with longer TTL)
    async def store_long_term_memory(self, lead_id: str, content: Dict[str, Any]) -> str:
        """Store long-term memory for a lead"""
        memory_id = str(uuid.uuid4())
        
        memory_data = {
            "memory_id": memory_id,
            "lead_id": lead_id,
            "content": content,
            "created_at": datetime.utcnow().isoformat(),
            "last_updated": datetime.utcnow().isoformat()
        }
        
        try:
            if self.redis_client:
                key = f"long_term:{lead_id}"
                ttl = settings.LONG_TERM_MEMORY_TTL
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self.redis_client.setex(key, ttl, json.dumps(memory_data))
                )
            else:
                self.memory_fallback["long_term"][lead_id] = memory_data
                
        except Exception as e:
            print(f"Long-term memory storage failed: {e}")
            
        return memory_id
    
    async def get_long_term_memory(self, lead_id: str) -> Dict[str, Any]:
        """Retrieve long-term memory for a lead"""
        try:
            if self.redis_client:
                key = f"long_term:{lead_id}"
                data = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self.redis_client.get(key)
                )
                if data:
                    return json.loads(data).get("content", {})
            else:
                memory = self.memory_fallback["long_term"].get(lead_id, {})
                return memory.get("content", {})
                
        except Exception as e:
            print(f"Long-term memory retrieval failed: {e}")
            
        return {}
    
    async def update_long_term_memory(self, lead_id: str, updates: Dict[str, Any]) -> bool:
        """Update existing long-term memory"""
        try:
            existing_memory = await self.get_long_term_memory(lead_id)
            existing_memory.update(updates)
            
            await self.store_long_term_memory(lead_id, existing_memory)
            return True
            
        except Exception as e:
            print(f"Long-term memory update failed: {e}")
            return False
    
    # Episodic Memory (In-memory with size limits)
    async def store_episodic_memory(self, scenario: str, action_sequence: List[Dict[str, Any]],
                                  outcome_score: float, notes: Optional[str] = None) -> str:
        """Store episodic memory of successful patterns"""
        episode_id = str(uuid.uuid4())
        
        episodic_data = {
            "episode_id": episode_id,
            "scenario": scenario,
            "action_sequence": action_sequence,
            "outcome_score": outcome_score,
            "notes": notes,
            "created_at": datetime.utcnow().isoformat()
        }
        
        try:
            if self.redis_client:
                key = f"episodic:{episode_id}"
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self.redis_client.set(key, json.dumps(episodic_data))
                )
                
                # Maintain episodic memory size limit
                await self.cleanup_episodic_memory()
            else:
                self.memory_fallback["episodic"].append(episodic_data)
                
                # Limit size
                if len(self.memory_fallback["episodic"]) > settings.EPISODIC_MEMORY_MAX_SIZE:
                    self.memory_fallback["episodic"] = sorted(
                        self.memory_fallback["episodic"],
                        key=lambda x: x["outcome_score"],
                        reverse=True
                    )[:settings.EPISODIC_MEMORY_MAX_SIZE]
                
        except Exception as e:
            print(f"Episodic memory storage failed: {e}")
            
        return episode_id
    
    async def get_episodic_memory(self, scenario: Optional[str] = None,
                                min_outcome_score: float = 0.0) -> List[Dict[str, Any]]:
        """Retrieve episodic memories matching criteria"""
        try:
            if self.redis_client:
                pattern = "episodic:*"
                keys = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self.redis_client.keys(pattern)
                )
                
                memories = []
                for key in keys:
                    data = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda k=key: self.redis_client.get(k)
                    )
                    if data:
                        memory = json.loads(data)
                        if (not scenario or memory.get("scenario") == scenario) and \
                           memory.get("outcome_score", 0) >= min_outcome_score:
                            memories.append(memory)
                
                return memories
            else:
                memories = self.memory_fallback["episodic"]
                filtered = []
                for memory in memories:
                    if (not scenario or memory.get("scenario") == scenario) and \
                       memory.get("outcome_score", 0) >= min_outcome_score:
                        filtered.append(memory)
                return filtered
                
        except Exception as e:
            print(f"Episodic memory retrieval failed: {e}")
            return []
    
    async def cleanup_episodic_memory(self):
        """Clean up old episodic memories to maintain size limits"""
        try:
            if not self.redis_client:
                return
                
            pattern = "episodic:*"
            keys = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.redis_client.keys(pattern)
            )
            
            if len(keys) > settings.EPISODIC_MEMORY_MAX_SIZE:
                # Get all memories with scores
                memories_with_keys = []
                for key in keys:
                    data = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda k=key: self.redis_client.get(k)
                    )
                    if data:
                        memory = json.loads(data)
                        memories_with_keys.append((key, memory.get("outcome_score", 0)))
                
                # Sort by outcome score and keep only top N
                memories_with_keys.sort(key=lambda x: x[1], reverse=True)
                keys_to_delete = [k for k, _ in memories_with_keys[settings.EPISODIC_MEMORY_MAX_SIZE:]]
                
                for key in keys_to_delete:
                    await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda k=key: self.redis_client.delete(k)
                    )
                    
        except Exception as e:
            print(f"Episodic memory cleanup failed: {e}")
    
    # Semantic Memory (Neo4j Knowledge Graph)
    async def store_semantic_triple(self, subject: str, predicate: str, object_: str,
                                  weight: float = 1.0, source: str = "system") -> bool:
        """Store semantic knowledge as a triple in the knowledge graph"""
        try:
            if self.neo4j_driver:
                with self.neo4j_driver.session() as session:
                    query = """
                    MERGE (s:Entity {name: $subject})
                    MERGE (o:Entity {name: $object})
                    MERGE (s)-[r:RELATION {
                        type: $predicate,
                        weight: $weight,
                        source: $source,
                        created_at: $created_at
                    }]->(o)
                    RETURN r
                    """
                    await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: session.run(query, {
                            "subject": subject,
                            "predicate": predicate,
                            "object": object_,
                            "weight": weight,
                            "source": source,
                            "created_at": datetime.utcnow().isoformat()
                        })
                    )
            else:
                # Fallback
                self.memory_fallback["semantic"].append({
                    "subject": subject,
                    "predicate": predicate,
                    "object": object_,
                    "weight": weight,
                    "source": source,
                    "created_at": datetime.utcnow().isoformat()
                })
                
            return True
            
        except Exception as e:
            print(f"Semantic triple storage failed: {e}")
            return False
    
    async def query_semantic_knowledge(self, entity: str, relation_type: Optional[str] = None,
                                     min_weight: float = 0.1) -> List[Dict[str, Any]]:
        """Query semantic knowledge graph for related entities"""
        try:
            if self.neo4j_driver:
                with self.neo4j_driver.session() as session:
                    if relation_type:
                        query = """
                        MATCH (s:Entity {name: $entity})-[r:RELATION]->(o:Entity)
                        WHERE r.type = $relation_type AND r.weight >= $min_weight
                        RETURN s.name as subject, r.type as predicate, o.name as object, r.weight as weight
                        """
                        params = {"entity": entity, "relation_type": relation_type, "min_weight": min_weight}
                    else:
                        query = """
                        MATCH (s:Entity {name: $entity})-[r:RELATION]->(o:Entity)
                        WHERE r.weight >= $min_weight
                        RETURN s.name as subject, r.type as predicate, o.name as object, r.weight as weight
                        """
                        params = {"entity": entity, "min_weight": min_weight}
                    
                    result = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: session.run(query, params)
                    )
                    
                    return [dict(record) for record in result]
            else:
                # Fallback
                results = []
                for triple in self.memory_fallback["semantic"]:
                    if triple.get("subject") == entity and triple.get("weight", 0) >= min_weight:
                        if not relation_type or triple.get("predicate") == relation_type:
                            results.append(triple)
                return results
                
        except Exception as e:
            print(f"Semantic knowledge query failed: {e}")
            return []
    
    # Memory Consolidation
    async def consolidate_memories(self, lead_id: str) -> Dict[str, Any]:
        """Consolidate memories across different types for insights"""
        consolidation_result = {
            "lead_id": lead_id,
            "consolidation_timestamp": datetime.utcnow().isoformat(),
            "insights": []
        }
        
        try:
            # Get all memory types for the lead
            short_term_memories = await self.get_short_term_memory(f"*{lead_id}*")
            long_term_memory = await self.get_long_term_memory(lead_id)
            episodic_memories = await self.get_episodic_memory()
            
            # Analyze patterns across memory types
            if short_term_memories:
                consolidation_result["insights"].append({
                    "type": "recent_activity",
                    "count": len(short_term_memories),
                    "latest_intent": self.extract_latest_intent(short_term_memories)
                })
            
            if long_term_memory:
                consolidation_result["insights"].append({
                    "type": "behavioral_pattern",
                    "preferred_channel": long_term_memory.get("preferred_channel"),
                    "engagement_trend": self.calculate_engagement_trend(long_term_memory)
                })
            
            # Find relevant episodic memories
            relevant_episodes = [ep for ep in episodic_memories 
                               if ep.get("outcome_score", 0) > 0.7]
            if relevant_episodes:
                consolidation_result["insights"].append({
                    "type": "successful_patterns",
                    "count": len(relevant_episodes),
                    "top_scenarios": list(set([ep.get("scenario") for ep in relevant_episodes[:5]]))
                })
            
            # Store consolidated insights back to long-term memory
            await self.update_long_term_memory(lead_id, {
                "last_consolidation": datetime.utcnow().isoformat(),
                "consolidated_insights": consolidation_result["insights"]
            })
            
        except Exception as e:
            print(f"Memory consolidation failed: {e}")
            consolidation_result["error"] = str(e)
        
        return consolidation_result
    
    def extract_latest_intent(self, short_term_memories: List[Dict[str, Any]]) -> str:
        """Extract the latest intent from short-term memories"""
        if not short_term_memories:
            return "unknown"
        
        # Sort by timestamp and get most recent
        sorted_memories = sorted(short_term_memories, 
                               key=lambda x: x.get("created_at", ""), 
                               reverse=True)
        
        latest_content = sorted_memories[0].get("content", {})
        return latest_content.get("active_intent", "unknown")
    
    def calculate_engagement_trend(self, long_term_memory: Dict[str, Any]) -> str:
        """Calculate engagement trend from long-term memory"""
        engagement_stats = long_term_memory.get("engagement_stats", {})
        sentiment_scores = engagement_stats.get("sentiment_scores", [])
        
        if len(sentiment_scores) < 3:
            return "insufficient_data"
        
        recent_avg = sum(sentiment_scores[-3:]) / 3
        if recent_avg > 0.3:
            return "positive"
        elif recent_avg < -0.3:
            return "negative"
        else:
            return "neutral"
    
    async def close_connections(self):
        """Close database connections"""
        try:
            if self.neo4j_driver:
                self.neo4j_driver.close()
            if self.redis_client:
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    self.redis_client.close
                )
        except Exception as e:
            print(f"Error closing memory connections: {e}")