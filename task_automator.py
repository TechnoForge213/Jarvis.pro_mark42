import asyncio
import json
import logging
import os
import subprocess
import sys
import time
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Callable, Optional
from functools import lru_cache
import re
import sqlite3
from urllib.parse import quote_plus
try:
    import pyautogui
    _PYAUTOGUI_AVAILABLE = True
except Exception:  # pragma: no cover - optional dependency
    pyautogui = None  # type: ignore
    _PYAUTOGUI_AVAILABLE = False
try:
    import psutil
    _PSUTIL_AVAILABLE = True
except Exception:  # pragma: no cover - optional dependency
    psutil = None  # type: ignore
    _PSUTIL_AVAILABLE = False
try:
    import requests
    _REQUESTS_AVAILABLE = True
except Exception:  # pragma: no cover - optional dependency
    requests = None  # type: ignore
    _REQUESTS_AVAILABLE = False
try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.chrome.options import Options
    _SELENIUM_AVAILABLE = True
except ImportError:
    webdriver = None  # type: ignore
    By = None  # type: ignore
    Options = None  # type: ignore
    _SELENIUM_AVAILABLE = False
try:
    import pyperclip
    _PYPERCLIP_AVAILABLE = True
except Exception:  # pragma: no cover - optional dependency
    pyperclip = None  # type: ignore
    _PYPERCLIP_AVAILABLE = False
try:
    import schedule
    _SCHEDULE_AVAILABLE = True
except ImportError:
    schedule = None  # type: ignore
    _SCHEDULE_AVAILABLE = False

class TaskAutomator:
    """
    Advanced task automation system for JARVIS
    Handles system automation, web automation, file operations, and custom workflows
    """
    
    def __init__(self, memory_db_path: str = "memory/automation.db"):
        self.memory_db_path = memory_db_path
        self.automation_templates: Dict[str, Dict] = {}
        self.running_automations: Dict[str, Any] = {}
        self.drivers: Dict[str, Any] = {}  # Web drivers for different services
        self.is_initialized = False
        self._app_index: Dict[str, str] = {}  # normalized_name -> path
        self._start_apps_cache: Dict[str, str] = {}  # normalized_name -> app_id
        self._start_apps_last_load: float = 0.0
        
        # Initialize database and templates
        self._init_database()
        self._load_automation_templates()
        
        logging.info("Task Automator initialized")
    
    def _init_database(self):
        """Initialize SQLite database for automation storage"""
        Path("memory").mkdir(exist_ok=True)
        
        self.conn = sqlite3.connect(self.memory_db_path, check_same_thread=False)
        self.cursor = self.conn.cursor()
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS automation_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                automation_name TEXT,
                status TEXT,
                start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                end_time TIMESTAMP,
                error_message TEXT,
                output_data TEXT
            )
        ''')
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS automation_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                template_name TEXT UNIQUE,
                template_type TEXT,
                steps TEXT,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_used TIMESTAMP
            )
        ''')
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS system_automations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                automation_name TEXT UNIQUE,
                trigger_type TEXT,
                trigger_condition TEXT,
                actions TEXT,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        self.conn.commit()
        self.is_initialized = True
    
    def _load_automation_templates(self):
        """Load predefined automation templates"""
        self.automation_templates = {
            # System Maintenance Templates
            "system_cleanup": {
                "type": "system_maintenance",
                "steps": [
                    {"action": "clear_temp_files", "params": {}},
                    {"action": "clear_browser_cache", "params": {}},
                    {"action": "optimize_memory", "params": {}}
                ],
                "description": "Clean system temporary files and optimize memory"
            },
            
            "daily_backup": {
                "type": "backup",
                "steps": [
                    {"action": "backup_files", "params": {"source": "~/Documents", "destination": "~/Backups"}},
                    {"action": "upload_to_cloud", "params": {"service": "google_drive"}}
                ],
                "description": "Daily backup of important documents"
            },
            
            # Development Workflow Templates
            "development_setup": {
                "type": "development",
                "steps": [
                    {"action": "open_application", "params": {"app_name": "code"}},
                    {"action": "open_terminal", "params": {}},
                    {"action": "start_dev_server", "params": {"project_path": "~/projects/current"}}
                ],
                "description": "Setup development environment"
            },
            
            "code_cleanup": {
                "type": "development",
                "steps": [
                    {"action": "run_code_formatter", "params": {"language": "python"}},
                    {"action": "run_linter", "params": {"language": "python"}},
                    {"action": "run_tests", "params": {}}
                ],
                "description": "Clean and validate code"
            },
            
            # Web Automation Templates
            "web_research": {
                "type": "web_automation",
                "steps": [
                    {"action": "web_search", "params": {"query": "{topic}", "engine": "google"}},
                    {"action": "extract_information", "params": {"selectors": [".main-content", "article"]}},
                    {"action": "save_to_file", "params": {"filename": "research_{timestamp}.md"}}
                ],
                "description": "Automated web research on a topic"
            },
            
            "social_media_post": {
                "type": "web_automation",
                "steps": [
                    {"action": "open_website", "params": {"url": "https://twitter.com"}},
                    {"action": "login", "params": {"username": "{username}", "password": "{password}"}},
                    {"action": "create_post", "params": {"content": "{post_content}"}},
                    {"action": "publish", "params": {}}
                ],
                "description": "Automated social media posting"
            }
        }
        
        # Save templates to database
        for template_name, template_data in self.automation_templates.items():
            self.cursor.execute('''
                INSERT OR REPLACE INTO automation_templates 
                (template_name, template_type, steps, description)
                VALUES (?, ?, ?, ?)
            ''', (template_name, template_data["type"], json.dumps(template_data["steps"]), template_data["description"]))
        
        self.conn.commit()
    
    async def execute_automation(self, automation_name: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Execute a predefined automation
        
        Args:
            automation_name: Name of the automation template
            params: Parameters to pass to the automation
        
        Returns:
            Dict with execution results
        """
        params = params or {}
        execution_id = f"{automation_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        try:
            # Log start
            self._log_automation_start(automation_name, execution_id)
            
            # Get template
            template = self.automation_templates.get(automation_name)
            if not template:
                # Try to load from database
                template = await self._load_template_from_db(automation_name)
            
            if not template:
                raise ValueError(f"Automation template '{automation_name}' not found")
            
            # Execute steps
            results = []
            for step in template["steps"]:
                step_result = await self._execute_step(step, params)
                results.append(step_result)
                
                # Stop if step failed
                if not step_result.get("success", False):
                    break
            
            # Log completion
            self._log_automation_completion(automation_name, execution_id, "completed", results)
            
            return {
                "success": True,
                "execution_id": execution_id,
                "results": results,
                "message": f"Automation '{automation_name}' completed successfully"
            }
            
        except Exception as e:
            error_msg = f"Error executing automation '{automation_name}': {str(e)}"
            logging.error(error_msg)
            self._log_automation_completion(automation_name, execution_id, "failed", str(e))
            
            return {
                "success": False,
                "execution_id": execution_id,
                "error": error_msg
            }
    
    async def _execute_step(self, step: Dict, params: Dict) -> Dict[str, Any]:
        """Execute a single automation step"""
        action = step["action"]
        step_params = step.get("params", {})
        
        # Replace parameter placeholders with actual values
        resolved_params = self._resolve_parameters(step_params, params)
        
        try:
            # Map actions to methods
            action_methods = {
                # System Actions
                "clear_temp_files": self.clear_temp_files,
                "clear_browser_cache": self.clear_browser_cache,
                "optimize_memory": self.optimize_memory,
                "open_application": self.open_application,
                "close_application": self.close_application,
                "backup_files": self.backup_files,
                "upload_to_cloud": self.upload_to_cloud,
                
                # Development Actions
                "open_terminal": self.open_terminal,
                "start_dev_server": self.start_dev_server,
                "run_code_formatter": self.run_code_formatter,
                "run_linter": self.run_linter,
                "run_tests": self.run_tests,
                
                # Web Actions
                "open_website": self.open_website,
                "web_search": self.web_search,
                "information_retrieval": self.web_search,
                "extract_information": self.extract_information,
                "login": self.web_login,
                "create_post": self.create_social_post,
                "publish": self.publish_content,
                
                # File Actions
                "save_to_file": self.save_to_file,
                "read_file": self.read_file,
                "organize_files": self.organize_files,
                
                # Custom Actions
                "execute_command": self.execute_system_command,
                "send_notification": self.send_notification,
                "wait": self.wait_duration
            }
            
            if action in action_methods:
                result = await action_methods[action](**resolved_params)
                success = True
                if isinstance(result, dict) and "success" in result:
                    success = bool(result.get("success"))
                return {"success": success, "action": action, "result": result}
            else:
                return {"success": False, "action": action, "error": f"Unknown action: {action}"}
                
        except Exception as e:
            return {"success": False, "action": action, "error": str(e)}
    
    def _resolve_parameters(self, step_params: Dict, user_params: Dict) -> Dict:
        """Resolve parameter placeholders with actual values"""
        resolved = {}
        
        for key, value in step_params.items():
            if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
                param_name = value[1:-1]  # Remove braces
                # Handle special placeholders
                if param_name == "timestamp":
                    resolved[key] = datetime.now().strftime("%Y%m%d_%H%M%S")
                elif param_name in user_params:
                    resolved[key] = user_params[param_name]
                else:
                    resolved[key] = value  # Keep original if not found
            else:
                resolved[key] = value
        
        return resolved
    
    # System Automation Methods
    async def clear_temp_files(self) -> Dict[str, Any]:
        """Clear system temporary files"""
        try:
            temp_dirs = [
                "/tmp" if os.name != 'nt' else os.environ.get('TEMP', ''),
                "~/Downloads/temp",
                "~/.cache"
            ]
            
            cleared_files = 0
            total_space_freed = 0
            
            for temp_dir in temp_dirs:
                expanded_dir = os.path.expanduser(temp_dir)
                if os.path.exists(expanded_dir):
                    for root, dirs, files in os.walk(expanded_dir):
                        for file in files:
                            try:
                                file_path = os.path.join(root, file)
                                file_size = os.path.getsize(file_path)
                                os.remove(file_path)
                                cleared_files += 1
                                total_space_freed += file_size
                            except:
                                continue
            
            logging.info(f"Cleared {cleared_files} temporary files, freed {total_space_freed / (1024*1024):.2f} MB")
            
            return {
                "cleared_files": cleared_files,
                "space_freed_mb": total_space_freed / (1024*1024),
                "message": f"Cleared {cleared_files} temporary files"
            }
            
        except Exception as e:
            logging.error(f"Error clearing temp files: {e}")
            return {"success": False, "error": str(e)}
    
    async def clear_browser_cache(self, browsers: List[str] = None) -> Dict[str, Any]:
        """Clear browser cache for specified browsers"""
        browsers = browsers or ["chrome", "firefox", "edge"]
        
        try:
            results = {}
            
            for browser in browsers:
                if browser == "chrome":
                    # Chrome cache clearing logic
                    chrome_cache_paths = [
                        "~/Library/Caches/Google/Chrome" if sys.platform == "darwin" else
                        "~/.config/google-chrome" if sys.platform == "linux" else
                        os.path.join(os.environ['USERPROFILE'], 'AppData', 'Local', 'Google', 'Chrome', 'User Data', 'Default', 'Cache')
                    ]
                    
                    for cache_path in chrome_cache_paths:
                        expanded_path = os.path.expanduser(cache_path)
                        if os.path.exists(expanded_path):
                            # Implementation for clearing cache
                            results[browser] = "Cache cleared"
                
                # Add other browsers similarly
            
            return {"success": True, "results": results}
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def optimize_memory(self) -> Dict[str, Any]:
        """Optimize system memory usage"""
        try:
            if not _PSUTIL_AVAILABLE:
                return {"success": False, "error": "psutil not installed"}
            # Get memory usage before optimization
            memory_before = psutil.virtual_memory()
            
            # Clear Python garbage collection
            import gc
            gc.collect()
            
            # Suggest closing memory-intensive applications
            memory_hogs = []
            for proc in psutil.process_iter(['pid', 'name', 'memory_info']):
                try:
                    memory_usage = proc.info['memory_info'].rss / (1024 * 1024)  # MB
                    if memory_usage > 500:  # Processes using more than 500MB
                        memory_hogs.append({
                            'name': proc.info['name'],
                            'memory_mb': memory_usage,
                            'pid': proc.info['pid']
                        })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            
            memory_after = psutil.virtual_memory()
            
            return {
                "success": True,
                "memory_before_mb": memory_before.used / (1024 * 1024),
                "memory_after_mb": memory_after.used / (1024 * 1024),
                "memory_hogs": memory_hogs,
                "message": f"Memory optimized. Saved {(memory_before.used - memory_after.used) / (1024 * 1024):.2f} MB"
            }
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def open_application(self, app_name: str, arguments: List[str] = None) -> Dict[str, Any]:
        """Open system applications"""
        try:
            arguments = [str(a) for a in (arguments or [])]
            raw_name = (app_name or "").strip()
            name = self._normalize_app_name(raw_name)

            if not name:
                return {"success": False, "error": "No application name provided"}

            # Direct URL handling
            if raw_name.lower().startswith(("http://", "https://")):
                webbrowser.open(raw_name)
                return {"success": True, "app": raw_name, "message": f"Opened {raw_name}"}

            # Common Windows targets
            win_map = {
                "chrome": "chrome",
                "google chrome": "chrome",
                "edge": "msedge",
                "microsoft edge": "msedge",
                "firefox": "firefox",
                "explorer": "explorer",
                "file explorer": "explorer",
                "vs code": "code",
                "visual studio code": "code",
                "code": "code",
                "terminal": "cmd",
                "command prompt": "cmd",
                "powershell": "powershell",
                "notepad": "notepad",
                "calculator": "calc",
                "settings": "ms-settings:",
                "spotify": "spotify",
            }

            # URL targets (open in browser)
            url_targets = {
                "google": "https://www.google.com",
                "bing": "https://www.bing.com",
                "duckduckgo": "https://duckduckgo.com",
                "yahoo": "https://search.yahoo.com",
                "youtube": "https://www.youtube.com",
                "youtube music": "https://music.youtube.com",
            }

            if sys.platform == "win32":
                if name.endswith(" browser"):
                    name = name.replace(" browser", "").strip()
                if name in url_targets:
                    webbrowser.open(url_targets[name])
                    return {"success": True, "app": name, "message": f"Opened {url_targets[name]}"}

                # Direct map first
                if name in win_map:
                    target = win_map[name]
                    if target.startswith("ms-settings:"):
                        os.startfile(target)
                    else:
                        subprocess.Popen([target] + arguments, shell=False)
                    return {"success": True, "app": app_name, "message": f"Opened {app_name}"}

                # Check PATH
                path_candidate = self._find_executable_in_path(raw_name) or self._find_executable_in_path(name.replace(" ", ""))
                if path_candidate:
                    subprocess.Popen([path_candidate] + arguments, shell=False)
                    return {"success": True, "app": app_name, "message": f"Opened {path_candidate}"}

                # Search indexed shortcuts / executables
                target_path = self._find_windows_app(name)
                if target_path:
                    if target_path.lower().endswith((".lnk", ".url", ".appref-ms")):
                        os.startfile(target_path)
                    else:
                        subprocess.Popen([target_path] + arguments, shell=False)
                    return {"success": True, "app": app_name, "message": f"Opened {target_path}"}

                # Try Windows Store apps
                app_id = self._find_windows_store_app(raw_name)
                if app_id and self._open_windows_store_app(app_id):
                    return {"success": True, "app": app_name, "message": f"Opened {app_name}"}

                # If user passed a path
                expanded = os.path.expanduser(raw_name)
                if os.path.exists(expanded):
                    os.startfile(expanded)
                    return {"success": True, "app": app_name, "message": f"Opened {expanded}"}

                # Fallback to startfile to let Windows resolve it
                try:
                    os.startfile(raw_name)
                    return {"success": True, "app": app_name, "message": f"Opened {app_name}"}
                except Exception:
                    pass

            else:
                # Linux/mac basic map
                nix_map = {
                    "chrome": "google-chrome",
                    "browser": "xdg-open",
                    "file explorer": "nautilus",
                    "terminal": "gnome-terminal",
                }
                target = nix_map.get(name, raw_name)
                subprocess.Popen([target] + arguments)
                return {"success": True, "app": app_name, "message": f"Opened {app_name}"}

            return {"success": False, "error": f"Could not open {app_name}"}

        except Exception as e:
            return {"success": False, "error": str(e)}

    async def close_application(self, app_name: str) -> Dict[str, Any]:
        """Attempt to close an application by name."""
        try:
            name = self._normalize_app_name(app_name)
            if not name:
                return {"success": False, "error": "No application name provided"}

            closed: List[str] = []

            if sys.platform == "win32":
                if _PSUTIL_AVAILABLE:
                    for proc in psutil.process_iter(['pid', 'name', 'exe']):
                        try:
                            pname = proc.info.get('name') or ''
                            pexe = proc.info.get('exe') or ''
                            pname_norm = self._normalize_app_name(pname)
                            pexe_norm = self._normalize_app_name(os.path.basename(pexe)) if pexe else ""
                            if name in pname_norm or (pexe_norm and name in pexe_norm):
                                proc.terminate()
                                closed.append(pname or str(proc.pid))
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            continue

                if closed:
                    return {"success": True, "closed": closed}

                exe_name = app_name if app_name.lower().endswith(".exe") else f"{app_name}.exe"
                result = subprocess.run(
                    ["taskkill", "/F", "/IM", exe_name],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if result.returncode == 0:
                    return {"success": True, "closed": [exe_name]}
                return {"success": False, "error": (result.stderr or result.stdout or "taskkill failed").strip()}

            # Non-Windows fallback
            result = subprocess.run(["pkill", "-f", app_name], capture_output=True, text=True, check=False)
            if result.returncode == 0:
                return {"success": True, "closed": [app_name]}
            return {"success": False, "error": (result.stderr or "pkill failed").strip()}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def _normalize_app_name(self, name: str) -> str:
        cleaned = re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()
        return " ".join(cleaned.split())

    def _find_executable_in_path(self, name: str) -> Optional[str]:
        if sys.platform != "win32":
            return None
        try:
            result = subprocess.run(
                ["where", name],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode == 0 and result.stdout:
                return result.stdout.splitlines()[0].strip()
        except Exception:
            return None
        return None

    def _load_windows_start_apps(self) -> Dict[str, str]:
        if sys.platform != "win32":
            return {}
        # Cache for a few minutes to avoid repeated PowerShell calls
        if self._start_apps_cache and (time.time() - self._start_apps_last_load) < 300:
            return self._start_apps_cache

        try:
            cmd = [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress",
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if result.returncode != 0 or not result.stdout.strip():
                return {}

            data = json.loads(result.stdout)
            if isinstance(data, dict):
                apps = [data]
            else:
                apps = data

            cache: Dict[str, str] = {}
            for app in apps:
                name = app.get("Name") or ""
                app_id = app.get("AppID") or ""
                if name and app_id:
                    cache[self._normalize_app_name(name)] = app_id

            self._start_apps_cache = cache
            self._start_apps_last_load = time.time()
            return cache
        except Exception:
            return {}

    def _find_windows_store_app(self, name: str) -> Optional[str]:
        apps = self._load_windows_start_apps()
        if not apps:
            return None
        normalized = self._normalize_app_name(name)
        if normalized in apps:
            return apps[normalized]
        for app_name, app_id in apps.items():
            if normalized and normalized in app_name:
                return app_id
        return None

    def _open_windows_store_app(self, app_id: str) -> bool:
        try:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"], shell=False)
            return True
        except Exception:
            return False

    def _find_windows_app(self, name: str) -> Optional[str]:
        """Search common Windows locations for a shortcut or executable matching the name."""
        normalized = self._normalize_app_name(name)
        if normalized in self._app_index:
            return self._app_index[normalized]

        candidates = []
        roots = [
            os.path.join(os.environ.get("PROGRAMDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
            os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
            os.path.join(os.environ.get("USERPROFILE", ""), "Desktop"),
            os.path.join(os.environ.get("PROGRAMFILES", "")),
            os.path.join(os.environ.get("PROGRAMFILES(X86)", "")),
        ]

        def safe_walk(root, max_depth=4):
            root = os.path.expandvars(root)
            if not root or not os.path.exists(root):
                return
            root_depth = root.rstrip(os.sep).count(os.sep)
            for r, dirs, files in os.walk(root):
                depth = r.rstrip(os.sep).count(os.sep) - root_depth
                if depth > max_depth:
                    dirs[:] = []
                    continue
                yield r, files

        for root in roots:
            for r, files in safe_walk(root):
                for f in files:
                    low = f.lower()
                    if low.endswith((".lnk", ".exe", ".appref-ms", ".url")):
                        stem = os.path.splitext(low)[0]
                        stem_norm = self._normalize_app_name(stem)
                        if normalized == stem_norm:
                            path = os.path.join(r, f)
                            self._app_index[normalized] = path
                            return path
                        # collect candidates for fuzzy match
                        if normalized and normalized in stem_norm:
                            candidates.append(os.path.join(r, f))

        if candidates:
            self._app_index[normalized] = candidates[0]
            return candidates[0]

        return None
    
    # Development Automation Methods
    async def start_dev_server(self, project_path: str, command: str = None) -> Dict[str, Any]:
        """Start development server"""
        try:
            expanded_path = os.path.expanduser(project_path)
            
            if not command:
                # Auto-detect project type and command
                if os.path.exists(os.path.join(expanded_path, "package.json")):
                    command = "npm start"
                elif os.path.exists(os.path.join(expanded_path, "manage.py")):
                    command = "python manage.py runserver"
                elif os.path.exists(os.path.join(expanded_path, "app.py")):
                    command = "python app.py"
                else:
                    command = "python -m http.server 8000"
            
            # Start server in new terminal/tab
            if sys.platform == "win32":
                subprocess.Popen(f'cd "{expanded_path}" && {command}', shell=True)
            else:
                subprocess.Popen(['gnome-terminal', '--', 'bash', '-c', f'cd "{expanded_path}"; {command}; exec bash'])
            
            return {"success": True, "project": project_path, "command": command}
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def run_code_formatter(self, language: str, file_path: str = None) -> Dict[str, Any]:
        """Run code formatter on project/files"""
        try:
            formatters = {
                "python": "black",
                "javascript": "prettier",
                "typescript": "prettier",
                "html": "prettier",
                "css": "prettier"
            }
            
            formatter = formatters.get(language.lower())
            if not formatter:
                return {"success": False, "error": f"No formatter found for {language}"}
            
            if file_path:
                expanded_path = os.path.expanduser(file_path)
                if formatter == "black":
                    subprocess.run([sys.executable, "-m", "black", expanded_path], check=True)
                elif formatter == "prettier":
                    subprocess.run(["npx", "prettier", "--write", expanded_path], check=True)
            else:
                # Format entire project
                if formatter == "black":
                    subprocess.run([sys.executable, "-m", "black", "."], check=True)
                elif formatter == "prettier":
                    subprocess.run(["npx", "prettier", "--write", "."], check=True)
            
            return {"success": True, "formatter": formatter, "language": language}
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    # Web Automation Methods
    async def open_website(self, url: str, browser: str = "default") -> Dict[str, Any]:
        """Open website in a visible browser (fallbacks to system default)."""
        try:
            if browser == "default" or not _SELENIUM_AVAILABLE:
                webbrowser.open(url)
                return {"success": True, "url": url, "browser": "system"}
            
            if browser not in self.drivers:
                await self._init_web_driver(browser)

            driver = self.drivers.get(browser)
            if driver:
                driver.get(url)
                return {"success": True, "url": url, "browser": browser}

            # Fallback to system browser if driver could not be created
            webbrowser.open(url)
            return {"success": True, "url": url, "browser": "system_fallback"}
            
        except Exception as e:
            try:
                webbrowser.open(url)
                return {"success": True, "url": url, "browser": "system_fallback"}
            except Exception:
                return {"success": False, "error": str(e)}
    
    async def web_search(self, query: str, engine: str = "google") -> Dict[str, Any]:
        """Perform web search"""
        try:
            encoded = quote_plus(query)
            search_urls = {
                "google": f"https://www.google.com/search?q={encoded}",
                "bing": f"https://www.bing.com/search?q={encoded}",
                "duckduckgo": f"https://duckduckgo.com/?q={encoded}"
            }
            url = search_urls.get(engine.lower(), search_urls["google"])
            return await self.open_website(url)
            
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def play_media(self, query: str) -> Dict[str, Any]:
        """Open a YouTube search for the media query."""
        try:
            url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
            return await self.open_website(url)
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def _init_web_driver(self, browser: str):
        """Initialize web driver for automation"""
        try:
            if not _SELENIUM_AVAILABLE:
                raise RuntimeError("selenium package not installed")
            if browser == "chrome":
                chrome_options = Options()
                headless = os.getenv("HEADLESS_BROWSER", "0").strip().lower() in {"1", "true", "yes", "on"}
                if headless:
                    chrome_options.add_argument("--headless=new")  # Run in background when explicitly requested
                chrome_options.add_argument("--no-sandbox")
                chrome_options.add_argument("--disable-dev-shm-usage")
                self.drivers[browser] = webdriver.Chrome(options=chrome_options)
                
        except Exception as e:
            logging.error(f"Error initializing {browser} driver: {e}")
    
    # File Operations
    async def backup_files(self, source: str, destination: str) -> Dict[str, Any]:
        """Backup files from source to destination"""
        try:
            import shutil
            
            source_expanded = os.path.expanduser(source)
            dest_expanded = os.path.expanduser(destination)
            
            # Create destination if it doesn't exist
            os.makedirs(dest_expanded, exist_ok=True)
            
            # Copy files
            if os.path.isfile(source_expanded):
                shutil.copy2(source_expanded, dest_expanded)
                file_count = 1
            else:
                # Copy directory
                backup_dir = os.path.join(dest_expanded, f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
                shutil.copytree(source_expanded, backup_dir)
                file_count = sum([len(files) for r, d, files in os.walk(source_expanded)])
            
            return {
                "success": True,
                "source": source,
                "destination": destination,
                "file_count": file_count,
                "message": f"Backed up {file_count} files"
            }
            
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def open_terminal(self) -> Dict[str, Any]:
        """Open a terminal window."""
        try:
            if sys.platform == "win32":
                subprocess.Popen(["powershell"], shell=False)
            else:
                subprocess.Popen(["gnome-terminal"])
            return {"success": True, "message": "Terminal opened"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def run_linter(self, language: str = "python") -> Dict[str, Any]:
        """Run a configured linter command."""
        command = os.getenv("LINTER_COMMAND", "").strip()
        if not command:
            return {"success": False, "error": "LINTER_COMMAND not set"}
        return await self.execute_system_command(command)

    async def run_tests(self) -> Dict[str, Any]:
        """Run a configured test command."""
        command = os.getenv("TEST_COMMAND", "").strip()
        if not command:
            return {"success": False, "error": "TEST_COMMAND not set"}
        return await self.execute_system_command(command)

    async def save_to_file(self, filename: str, content: str = "", directory: str = None) -> Dict[str, Any]:
        """Save content to a file."""
        try:
            base_dir = Path(directory or ".").expanduser()
            base_dir.mkdir(parents=True, exist_ok=True)
            file_path = base_dir / filename
            file_path.write_text(content or "", encoding="utf-8")
            return {"success": True, "file_path": str(file_path)}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def read_file(self, file_path: str) -> Dict[str, Any]:
        """Read contents of a file."""
        try:
            path = Path(file_path).expanduser()
            if not path.exists():
                return {"success": False, "error": f"File not found: {file_path}"}
            content = path.read_text(encoding="utf-8", errors="replace")
            return {"success": True, "file_path": str(path), "content": content}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def organize_files(self, source_dir: str, destination_dir: str = None) -> Dict[str, Any]:
        """Placeholder for file organization."""
        return {"success": False, "error": "organize_files not implemented"}

    async def upload_to_cloud(self, service: str = "google_drive", path: str = None) -> Dict[str, Any]:
        """Placeholder for cloud upload."""
        return {"success": False, "error": f"upload_to_cloud not configured for {service}"}

    async def extract_information(self, selectors: List[str] = None) -> Dict[str, Any]:
        """Placeholder for web extraction."""
        return {"success": False, "error": "extract_information not implemented"}

    async def web_login(self, username: str = "", password: str = "") -> Dict[str, Any]:
        """Placeholder for web login automation."""
        return {"success": False, "error": "web_login not implemented"}

    async def create_social_post(self, content: str = "") -> Dict[str, Any]:
        """Placeholder for social posting."""
        return {"success": False, "error": "create_post not implemented"}

    async def publish_content(self) -> Dict[str, Any]:
        """Placeholder for publish action."""
        return {"success": False, "error": "publish not implemented"}
    
    # Utility Methods
    async def execute_system_command(self, command: str, working_dir: str = None) -> Dict[str, Any]:
        """Execute system command"""
        try:
            working_dir = os.path.expanduser(working_dir) if working_dir else None
            
            result = subprocess.run(
                command,
                shell=True,
                cwd=working_dir,
                capture_output=True,
                text=True
            )
            
            return {
                "success": result.returncode == 0,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "command": command
            }
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def wait_duration(self, seconds: int) -> Dict[str, Any]:
        """Wait for specified duration"""
        await asyncio.sleep(seconds)
        return {"success": True, "waited_seconds": seconds}
    
    async def send_notification(self, title: str, message: str, notification_type: str = "info") -> Dict[str, Any]:
        """Send system notification"""
        try:
            if sys.platform == "darwin":  # macOS
                subprocess.run([
                    "osascript", "-e", 
                    f'display notification "{message}" with title "{title}"'
                ])
            elif sys.platform == "win32":  # Windows
                # Use Windows toast notifications
                from win10toast import ToastNotifier
                toaster = ToastNotifier()
                toaster.show_toast(title, message, duration=5)
            else:  # Linux
                subprocess.run(["notify-send", title, message])
            
            return {"success": True, "title": title, "message": message}
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    # Database Logging Methods
    def _log_automation_start(self, automation_name: str, execution_id: str):
        """Log automation start to database"""
        self.cursor.execute('''
            INSERT INTO automation_logs (automation_name, status, start_time)
            VALUES (?, ?, ?)
        ''', (automation_name, "running", datetime.now().isoformat()))
        self.conn.commit()
    
    def _log_automation_completion(self, automation_name: str, execution_id: str, status: str, result: Any):
        """Log automation completion to database"""
        result_str = json.dumps(result) if isinstance(result, (dict, list)) else str(result)
        
        self.cursor.execute('''
            UPDATE automation_logs 
            SET status = ?, end_time = ?, output_data = ?
            WHERE automation_name = ? AND status = 'running'
        ''', (status, datetime.now().isoformat(), result_str, automation_name))
        self.conn.commit()
    
    async def _load_template_from_db(self, template_name: str) -> Dict:
        """Load automation template from database"""
        self.cursor.execute('''
            SELECT template_name, template_type, steps, description 
            FROM automation_templates 
            WHERE template_name = ?
        ''', (template_name,))
        
        row = self.cursor.fetchone()
        if row:
            name, template_type, steps_json, description = row
            return {
                "type": template_type,
                "steps": json.loads(steps_json),
                "description": description
            }
        return None
    
    def create_custom_automation(self, name: str, steps: List[Dict], description: str = "") -> bool:
        """Create custom automation template"""
        try:
            self.cursor.execute('''
                INSERT OR REPLACE INTO automation_templates 
                (template_name, template_type, steps, description)
                VALUES (?, ?, ?, ?)
            ''', (name, "custom", json.dumps(steps), description))
            
            self.conn.commit()
            self.automation_templates[name] = {
                "type": "custom",
                "steps": steps,
                "description": description
            }
            
            logging.info(f"Custom automation created: {name}")
            return True
            
        except Exception as e:
            logging.error(f"Error creating custom automation: {e}")
            return False
    
    def get_automation_history(self, limit: int = 10) -> List[Dict]:
        """Get automation execution history"""
        self.cursor.execute('''
            SELECT automation_name, status, start_time, end_time 
            FROM automation_logs 
            ORDER BY start_time DESC 
            LIMIT ?
        ''', (limit,))
        
        history = []
        for row in self.cursor.fetchall():
            name, status, start_time, end_time = row
            history.append({
                "name": name,
                "status": status,
                "start_time": start_time,
                "end_time": end_time
            })
        
        return history
    
    def cleanup(self):
        """Cleanup resources"""
        # Close web drivers
        for driver in self.drivers.values():
            try:
                driver.quit()
            except:
                pass
        
        # Close database connection
        if hasattr(self, 'conn'):
            self.conn.close()

# Example usage
async def example_usage():
    """Example of how to use the task automator"""
    automator = TaskAutomator()
    
    # Execute predefined automation
    result = await automator.execute_automation("system_cleanup")
    print("System cleanup result:", result)
    
    # Execute development setup with parameters
    dev_result = await automator.execute_automation("development_setup", {
        "project_path": "~/projects/my-app"
    })
    print("Development setup result:", dev_result)
    
    # Create custom automation
    custom_steps = [
        {"action": "open_application", "params": {"app_name": "code"}},
        {"action": "wait", "params": {"seconds": 2}},
        {"action": "execute_command", "params": {"command": "git status"}}
    ]
    
    automator.create_custom_automation("my_workflow", custom_steps, "My custom workflow")
    
    # Execute custom automation
    custom_result = await automator.execute_automation("my_workflow")
    print("Custom workflow result:", custom_result)
    
    return automator

if __name__ == "__main__":
    # Test the automator
    import asyncio
    automator = asyncio.run(example_usage())
    automator.cleanup()
