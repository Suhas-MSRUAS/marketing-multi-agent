#!/usr/bin/env python3
"""
Marketing Multi-Agent System - Main Entry Point
Production-ready deployment with multiple transport layers
"""

import asyncio
import signal
import sys
import logging
from typing import Optional
import uvicorn
from concurrent.futures import ThreadPoolExecutor

from src.transport.websocket_server import WebSocketServer
from src.transport.http_server import app
from src.config import settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('marketing_system.log')
    ]
)

logger = logging.getLogger(__name__)

class MarketingSystemServer:
    def __init__(self):
        self.websocket_server: Optional[WebSocketServer] = None
        self.http_server_task: Optional[asyncio.Task] = None
        self.shutdown_event = asyncio.Event()
        
    async def start(self):
        """Start all server components"""
        logger.info("Starting Marketing Multi-Agent System")
        
        try:
            # Start WebSocket server
            self.websocket_server = WebSocketServer()
            websocket_task = asyncio.create_task(self.websocket_server.start_server())
            
            # Start HTTP server
            config = uvicorn.Config(
                app=app,
                host=settings.HOST,
                port=settings.PORT,
                log_level="info",
                access_log=True,
                loop="asyncio"
            )
            http_server = uvicorn.Server(config)
            self.http_server_task = asyncio.create_task(http_server.serve())
            
            logger.info(f"HTTP server started on http://{settings.HOST}:{settings.PORT}")
            logger.info(f"WebSocket server started on ws://{settings.HOST}:{settings.WEBSOCKET_PORT}")
            logger.info(f"API documentation available at http://{settings.HOST}:{settings.PORT}/docs")
            
            # Setup signal handlers
            self.setup_signal_handlers()
            
            # Wait for shutdown signal
            await self.shutdown_event.wait()
            
        except Exception as e:
            logger.error(f"Server startup failed: {e}")
            raise
    
    def setup_signal_handlers(self):
        """Setup graceful shutdown signal handlers"""
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, initiating graceful shutdown...")
            asyncio.create_task(self.shutdown())
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    async def shutdown(self):
        """Graceful shutdown of all server components"""
        logger.info("Shutting down Marketing Multi-Agent System...")
        
        # Signal shutdown
        self.shutdown_event.set()
        
        # Cancel HTTP server
        if self.http_server_task:
            self.http_server_task.cancel()
            try:
                await self.http_server_task
            except asyncio.CancelledError:
                pass
        
        # WebSocket server shutdown is handled by the context manager
        
        logger.info("Marketing Multi-Agent System shutdown complete")

async def main():
    """Main application entry point"""
    server = MarketingSystemServer()
    
    try:
        await server.start()
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    except Exception as e:
        logger.error(f"Application error: {e}")
        sys.exit(1)
    finally:
        await server.shutdown()

if __name__ == "__main__":
    # Run the main application
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Application interrupted by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)