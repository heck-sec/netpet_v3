#!/usr/bin/env python3
"""
NetPet Command Executor - Global error handling wrapper
EVERY command goes through this so failures are NEVER silent
"""
import logging
import traceback
from typing import Callable, Any
from functools import wraps

logger = logging.getLogger('netpet.executor')

def safe_execute(command_name: str, send_msg: Callable, handler: Callable, *args, **kwargs) -> bool:
    """
    Execute a command handler with guaranteed error feedback.
    
    Args:
        command_name: The command being executed (e.g., '/where')
        send_msg: Function to send messages back to user
        handler: The actual command handler function
        *args, **kwargs: Arguments to pass to handler
        
    Returns:
        True if command succeeded, False if it failed
    """
    try:
        handler(send_msg, *args, **kwargs)
        return True
    except Exception as e:
        error_msg = f"❌ {command_name} error: {str(e)}"
        logger.error(f"{command_name} failed: {e}", exc_info=True)
        
        try:
            send_msg(error_msg)
        except Exception as send_error:
            logger.error(f"Failed to send error message: {send_error}")
        
        return False


def command_handler(command_name: str):
    """
    Decorator for command handlers that adds automatic error handling.
    
    Usage:
        @command_handler('/mycommand')
        def handle_mycommand(send_msg, args):
            # If this throws, user gets error message
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(send_msg: Callable, *args, **kwargs):
            try:
                return func(send_msg, *args, **kwargs)
            except Exception as e:
                error_msg = f"❌ {command_name} error: {str(e)}"
                logger.error(f"{command_name} failed: {e}", exc_info=True)
                try:
                    send_msg(error_msg)
                except:
                    pass
                return None
        return wrapper
    return decorator


def send_loading(send_msg: Callable, command_name: str, action: str = "Processing"):
    """Send a loading message for long-running commands"""
    try:
        send_msg(f"⏳ {action}...")
    except:
        pass


class CommandResult:
    """Structured result from command execution"""
    def __init__(self, success: bool, message: str = "", data: Any = None):
        self.success = success
        self.message = message
        self.data = data
    
    def send(self, send_msg: Callable):
        """Send the result to user"""
        if self.message:
            send_msg(self.message)


# Example usage pattern for new commands:
"""
from core.command_executor import command_handler, send_loading

@command_handler('/mycommand')
def handle_mycommand(send_msg: Callable, args: str):
    send_loading(send_msg, '/mycommand', 'Scanning')
    
    # Do work - any exception auto-sends error to user
    result = do_something()
    
    send_msg(f"✅ Done: {result}")
"""

