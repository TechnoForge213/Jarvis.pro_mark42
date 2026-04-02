import os
import subprocess
import psutil
import asyncio
from datetime import datetime

class SystemController:
    def __init__(self):
        self.system_info = {}
    
    async def execute_command(self, command_type, details):
        """Execute system commands based on voice input"""
        if command_type == "open_app":
            return self._open_application(details)
        elif command_type == "system_info":
            return self._get_system_status()
        elif command_type == "automate_task":
            return await self._automate_task(details)
    
    def _open_application(self, app_name):
        """Open applications by voice command"""
        app_map = {
            "browser": "chrome",
            "code editor": "code",
            "terminal": "terminal"
        }
        # Implementation for opening apps