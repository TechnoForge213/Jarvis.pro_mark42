# main.py
import asyncio
import uvicorn 
import json
import os
import random
import re
import sys
import subprocess
import threading
import logging
import webbrowser
from urllib.parse import quote_plus
from pathlib import Path
from typing import Optional
from datetime import datetime
try:
    from dotenv import load_dotenv  # type: ignore[import-untyped]
except ImportError:
    load_dotenv = lambda *_, **__: None  # noqa: E731
try:
    from core.skills.web_searcher import WebSearcher
except Exception:
    WebSearcher = None
try:
    from core.skills.finance import FinanceAssistant
except Exception:
    FinanceAssistant = None
try:
    from core.enterprise.forecasting import IndustryForecastingService
except Exception:
    IndustryForecastingService = None

# Ensure Windows consoles don't crash on emoji/unicode output
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))


# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Load environment variables (always resolve from project root)
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ENV_PATH = _PROJECT_ROOT / ".env"
if _ENV_PATH.exists():
    load_dotenv(_ENV_PATH)
else:
    # Fallback to CWD if a .env is provided there
    load_dotenv()

print("Initializing JARVIS...")

def create_basic_modules():
    """Create basic module files if they don't exist"""
    import os
    from pathlib import Path
    
    # Memory Manager
    memory_code = """
import sqlite3
from pathlib import Path
import asyncio

class MemoryManager:
    def __init__(self, db_path="memory/jarvis_memory.db"):
        self.db_path = db_path
        self._init_database()
    
    def _init_database(self):
        Path("memory").mkdir(exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_input TEXT,
                assistant_response TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        self.conn.commit()
    
    async def load_memory(self):
        return True
    
    def store_interaction(self, user_input, assistant_response):
        self.cursor.execute(
            "INSERT INTO conversations (user_input, assistant_response) VALUES (?, ?)",
            (user_input, assistant_response)
        )
        self.conn.commit()
    
    def get_context(self):
        return {"recent_conversations": [], "timestamp": "now"}
"""
    Path("core/brain/memory_manager.py").write_text(memory_code.strip())
    print("✅ Created: core/brain/memory_manager.py")

    # Decision Engine
    decision_code = '''
import asyncio
from datetime import datetime

class DecisionEngine:
    def __init__(self, memory_manager):
        self.memory = memory_manager
    
    async def analyze_command(self, command):
        command_lower = command.lower()
        analysis = {
            "intent": "conversation",
            "confidence": 0.8,
            "type": "general"
        }
        
        if any(word in command_lower for word in ["open", "start", "launch"]):
            analysis["intent"] = "system_control"
        elif any(word in command_lower for word in ["search", "find"]):
            analysis["intent"] = "search"
        elif any(word in command_lower for word in ["what", "how", "why"]):
            analysis["intent"] = "question"
        elif any(word in command_lower for word in ["time", "date"]):
            analysis["intent"] = "information"
            
        return analysis
    
    async def formulate_response(self, command, analysis, context=None):
        command_lower = command.lower()
        
        if any(word in command_lower for word in ["hello", "hi", "hey"]):
            return "Hello! How can I assist you today?"
        elif "time" in command_lower:
            current_time = datetime.now().strftime("%I:%M %p")
            return f"The current time is {current_time}"
        elif "date" in command_lower:
            current_date = datetime.now().strftime("%A, %B %d, %Y")
            return f"Today is {current_date}"
        else:
            return f"I understand you said: {command}. How can I help you with that?"
'''
    Path("core/brain/decision_engine.py").write_text(decision_code.strip())
    print("✅ Created: core/brain/decision_engine.py")

    # Speech Recognition
    speech_code = '''
import asyncio
import speech_recognition as sr

class SpeechRecognizer:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()
        print("✅ Speech recognition initialized")
        
    async def listen(self):
        """Listen for voice input"""
        try:
            with self.microphone as source:
                print("🎤 Listening... (say something)")
                audio = await asyncio.to_thread(self.recognizer.listen, source, timeout=10)
                text = await asyncio.to_thread(self.recognizer.recognize_google, audio)
                print(f"🎯 Heard: {text}")
                return text
        except sr.WaitTimeoutError:
            return None
        except Exception as e:
            print(f"❌ Speech recognition error: {e}")
            return None
'''
    Path("core/voice/speech_recognition.py").write_text(speech_code.strip())
    print("✅ Created: core/voice/speech_recognition.py")

    # Text to Speech
    tts_code = '''
import pyttsx3
import asyncio

class TextToSpeech:
    def __init__(self):
        self.engine = pyttsx3.init()
        print("✅ Text-to-speech initialized")
        
    def set_voice(self, voice_type):
        """Set voice type"""
        voices = self.engine.getProperty('voices')
        if voices:
            self.engine.setProperty('voice', voices[0].id)
        self.engine.setProperty('rate', 180)
        self.engine.setProperty('volume', 0.8)
    
    async def speak(self, text):
        """Speak text"""
        print(f"🔊 Speaking: {text}")
        self.engine.say(text)
        self.engine.runAndWait()
'''
    Path("core/voice/text_to_speech.py").write_text(tts_code.strip())
    print("✅ Created: core/voice/text_to_speech.py")

    # System Controller
    system_code = '''
class SystemController:
    def __init__(self):
        pass
'''
    Path("core/automation/system_controller.py").write_text(system_code.strip())
    print("✅ Created: core/automation/system_controller.py")


# Import core modules (no destructive fallbacks)
from core.brain.memory_manager import MemoryManager
from core.brain.decision_engine import DecisionEngine
from core.voice.speech_recognition import SpeechRecognizer
from core.voice.text_to_speech import TextToSpeech
from core.automation.system_controller import SystemController
from core.automation.task_automator import TaskAutomator

class JARVIS:
    def __init__(self):
        # Basic logging so mic/recognition failures are visible
        logging.basicConfig(
            level=os.getenv("LOG_LEVEL", "INFO").upper(),
            format="%(asctime)s %(levelname)s %(message)s",
        )

        self.memory = MemoryManager()
        self.brain = DecisionEngine(self.memory)
        self.listener = SpeechRecognizer(self.memory)
        self.speaker = TextToSpeech()
        self.system = SystemController()
        self.automator = TaskAutomator()
        self.problem_solver = None
        self.web_searcher = None
        self.image_generator = None
        self.nano_banana = None
        self.finance = None
        self.llm_chat = None
        self.email_automator = None
        self.doc_generator = None
        self.data_pipeline = None
        self.code_executor = None
        self.api_integrator = None
        self.industry_forecaster = None
        self.is_active = False
        self.is_sleeping = False
        self.username = os.getenv('USERNAME', 'Sir')
        self.frontend_process = None

        self.listen_timeout = float(os.getenv("LISTEN_TIMEOUT", "5"))
        self.command_phrase_time_limit = float(
            os.getenv("COMMAND_PHRASE_TIME_LIMIT", os.getenv("PHRASE_TIME_LIMIT", "12"))
        )
        self.wake_word_timeout = float(os.getenv("WAKE_WORD_TIMEOUT", "1"))
        self.command_timeout = float(os.getenv("COMMAND_LISTEN_TIMEOUT", "10"))
        # By default DO NOT open a visible browser tab for questions.
        # Answers should be fetched and summarized in the background.
        self.open_browser_on_questions = os.getenv("OPEN_BROWSER_ON_QUESTIONS", "0").strip().lower() in {
            "1", "true", "yes", "y", "on"
        }

        # If true, user must say wake word before commands.
        # Default off because many users expect "ask and get answer" behavior.
        self.require_wake_word = os.getenv("REQUIRE_WAKE_WORD", "0").strip().lower() in {
            "1", "true", "yes", "y", "on"
        }

        # Optional modules
        try:
            from core.brain.problem_solver import ProblemSolver
            self.problem_solver = ProblemSolver(self.memory)
        except Exception as e:
            logging.warning(f"Problem solver unavailable: {e}")

        try:
            from core.skills.web_searcher import WebSearcher
            self.web_searcher = WebSearcher(self.memory)
        except Exception as e:
            logging.warning(f"Web searcher unavailable: {e}")

        if FinanceAssistant: 
            try:
                self.finance = FinanceAssistant(self.memory)
            except Exception as e:
                logging.warning(f"Finance assistant unavailable: {e}")

        try:
            from core.image_generation.nano_banana import NanoBananaGenerator
            self.nano_banana = NanoBananaGenerator(self.memory)
        except Exception as e:
            logging.warning(f"Nano Banana generator unavailable: {e}")

        try:
            from core.skills.image_generator import ImageGenerator
            self.image_generator = ImageGenerator(self.memory)
        except Exception as e:
            logging.warning(f"Image generator unavailable: {e}")

        try:
            from core.skills.llm_chat import LLMChatService
            self.llm_chat = LLMChatService(self.memory)
        except Exception as e:
            logging.warning(f"LLM chat unavailable: {e}")

        # Phase 3: Industry-level automation modules
        try:
            from core.automation.email_automator import EmailAutomator
            self.email_automator = EmailAutomator(self.memory, self.llm_chat)
        except Exception as e:
            logging.warning(f"Email automator unavailable: {e}")

        try:
            from core.automation.doc_generator import DocGenerator
            self.doc_generator = DocGenerator(self.memory, self.llm_chat)
        except Exception as e:
            logging.warning(f"Doc generator unavailable: {e}")

        try:
            from core.automation.data_pipeline import DataPipeline
            self.data_pipeline = DataPipeline(self.memory)
        except Exception as e:
            logging.warning(f"Data pipeline unavailable: {e}")

        try:
            from core.skills.code_executor import CodeExecutor
            self.code_executor = CodeExecutor(self.memory)
        except Exception as e:
            logging.warning(f"Code executor unavailable: {e}")

        try:
            from core.automation.api_integrator import APIIntegrator
            self.api_integrator = APIIntegrator(self.memory)
        except Exception as e:
            logging.warning(f"API integrator unavailable: {e}")

        if IndustryForecastingService:
            try:
                self.industry_forecaster = IndustryForecastingService()
            except Exception as e:
                logging.warning(f"Industry forecasting unavailable: {e}")
        
    async def initialize(self):
        """Initialize all systems"""
        print("🚀 Starting JARVIS System...")

        # Start API server (same event loop) so frontend can chat
        await self._start_api_server()
        # Start frontend in background (if UI exists)
        await self._start_frontend()
        
        # Initialize backend systems
        await self.memory.load_memory()
        self.speaker.set_voice("futuristic")
        
        print("✅ JARVIS Systems Online")
        print("🌐 API: http://localhost:8000  |  Frontend: http://localhost:3000 (if available)")
        print("🔊 Voice system ready")
        
        # Welcome message
        welcome_text = f"Hey {self.username}! I am Jarvis and I am your personal AI assistant. You can ask me anything I am here to guide you 24 hours a day 7 days a week."
        await self.speaker.speak(welcome_text)
        
    async def _start_api_server(self):
        """Start FastAPI server in same event loop so /api/chat can call process_command."""
        try:
            from core.api.server import create_app, set_jarvis
            set_jarvis(self)
            app = create_app()
            config = uvicorn.Config(app, host="0.0.0.0", port=int(os.getenv("BACKEND_PORT", "8000")), log_level="warning")
            server = uvicorn.Server(config)
            asyncio.create_task(server.serve())
        except Exception as e:
            logging.warning("API server not started: %s", e)

    async def _start_frontend(self):
        """Start the React frontend in background"""
        def run_frontend():
            try:
                project_root = Path(__file__).resolve().parents[2]
                ui_path = project_root / "ui"
                if ui_path.exists() and ((ui_path / "package.json").exists() or (ui_path / "Package.json").exists()):
                    print("🌐 Starting frontend...")
                    # Don't block waiting for dev server; run it detached.
                    subprocess.Popen(
                        ["npm", "run", "dev"],
                        cwd=str(ui_path),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                else:
                    print("ℹ️  Frontend not available - running in voice-only mode")
            except Exception as e:
                print(f"ℹ️  Frontend not started: {e}")
        
        # Start frontend in a separate thread
        frontend_thread = threading.Thread(target=run_frontend, daemon=True)
        frontend_thread.start()
        
    async def main_loop(self):
        """Main interaction loop"""
        self.is_active = True
        if self.require_wake_word:
            print("\n🎯 Voice system activated. Say 'Jarvis' to start talking!")
        else:
            print("\n🎯 Voice system activated. Start speaking your query.")
        print("💡 Try commands like: 'what time is it', 'hello', 'what's the date'")
        print("⏹️  Press Ctrl+C to shutdown\n")
        
        while self.is_active:
            try:
                if self.is_sleeping:
                    # Sleep mode: only listen for wake-up phrase, no text fallback.
                    wake_text = await self.listener.listen(
                        timeout=self.wake_word_timeout,
                        phrase_time_limit=getattr(self.listener, "wake_word_phrase_time_limit", 3),
                    )
                    if wake_text and self._is_wake_command(wake_text):
                        self.is_sleeping = False
                        response = "I'm back. What’s up?"
                        print(f"JARVIS: {response}")
                        try:
                            await self._speak_interruptible(response)
                        except Exception:
                            pass
                    await asyncio.sleep(0.05)
                    continue

                command = None
                if self.require_wake_word and hasattr(self.listener, "listen_for_wake_word"):
                    wake = await self.listener.listen_for_wake_word(timeout=self.wake_word_timeout)
                    if wake:
                        command = await self.listener.listen_for_command(timeout=self.command_timeout)
                        if command:
                            command = self._remove_wake_word(command)
                else:
                    # No wake word requirement: just listen for a command.
                    command = await self.listener.listen(
                        timeout=self.listen_timeout,
                        phrase_time_limit=self.command_phrase_time_limit,
                    )
                    if command:
                        command = self._remove_wake_word(command)

                # Text fallback if mic fails
                if not command and os.getenv("ALLOW_TEXT_INPUT_FALLBACK", "1") in {"1", "true", "yes"}:
                    try:
                        command = (await asyncio.to_thread(input, "Type command (mic unavailable): ")).strip()
                    except Exception:
                        command = None

                clean_command = (command or "").strip()
                if not clean_command:
                    # e.g. user only said "Jarvis"
                    await asyncio.sleep(0.05)
                    continue

                response = await self.process_command(clean_command)
                if response:
                    print(f"JARVIS: {response}")
                    try:
                        await self._speak_interruptible(response)
                    except Exception:
                        pass

            except Exception as e:
                logging.exception(f"Main loop error: {e}")
                await asyncio.sleep(0.2)
                
    async def process_command(self, command):
        """Process and respond to commands"""
        print(f"[process] {command}")

        # Sleep / wake commands
        if self._is_sleep_command(command):
            self.is_sleeping = True
            return "Alright, I’m going to sleep. Say 'Jarvis wake up' when you need me."
        if self._is_wake_command(command):
            self.is_sleeping = False
            return "I’m awake. What’s up?"
        
        # Image generation commands (handle early)
        if self._is_image_command(command):
            return await self._handle_image_command(command)

        # Email commands
        if self._is_email_command(command):
            return await self._handle_email_command(command)

        # Document generation commands
        if self._is_document_command(command):
            return await self._handle_document_command(command)

        # Code execution commands
        if self._is_code_exec_command(command):
            return await self._handle_code_exec_command(command)

        # Analyze command intent
        analysis = await self.brain.analyze_command(command)

        forecast_response = await self._try_answer_forecast(command)
        finance_response = None if forecast_response else await self._try_answer_finance(command)
        info_response = forecast_response or finance_response or await self._try_answer_question(command, analysis)
        info_text = info_response.get("text") if info_response else None
        info_success = bool(info_response.get("success")) if info_response else False
        info_topic = info_response.get("topic") if info_response else None

        # High-intelligence LLM fallback: coding, trading, and any domain
        if self.llm_chat and self.llm_chat.is_available():
            use_llm = (
                not info_text
                or (info_response and info_response.get("source") == "fallback")
                or self._should_use_llm(command, analysis)
            )
            if use_llm:
                try:
                    ctx = await self.memory.get_context()
                    history = await self._get_recent_conversation_for_llm()
                    llm_result = await self.llm_chat.chat(
                        command, context=ctx, conversation_history=history, max_tokens=1024
                    )
                    if llm_result.get("success") and llm_result.get("text"):
                        info_text = llm_result.get("text")
                        info_success = True
                        info_topic = info_topic or self._extract_topic(command)
                except Exception as e:
                    logging.debug("LLM fallback failed: %s", e)

        # Execute planned actions so Jarvis actually does things
        actions = analysis.get("required_actions", [])
        if analysis.get("intent") in {"questions", "search_queries"} and not self._should_open_browser(command):
            actions = [a for a in actions if a not in {"web_search", "information_retrieval"}]
        elif info_text and not self._should_open_browser(command):
            actions = [a for a in actions if a not in {"web_search", "information_retrieval"}]
        action_results = await self._execute_actions(actions, analysis)
        
        # Generate response
        if info_text:
            response = info_text
        else:
            response = await self.brain.formulate_response(
                command, analysis, context=await self.memory.get_context()
            )

        # Summarize action results in the spoken response
        if action_results:
            response = self._merge_action_feedback(response, action_results)

        # Apply response length preferences (short / sentences / words / lines)
        response_constraints = await self._get_response_constraints(command)
        if response_constraints:
            response = self._apply_response_constraints(response, response_constraints)
        else:
            # Add light humor + suggestions when no strict length requested
            if self._should_style_response(response, info_success):
                response = self._add_funny_tone(response, command, topic=info_topic)
                response = self._add_topic_suggestions(response, command, topic=info_topic)
           
        # Store in memory
        try:
            await self.memory.store_conversation(
                user_input=command,
                assistant_response=response,
                intent=str(analysis.get("intent")) if analysis else None,
                confidence=float(analysis.get("confidence", 0.0)) if analysis else 0.0,
            )
            summary = self._summarize_exchange(command, response)
            await self.memory.store_summary(summary)
            await self._learn_user_facts(command)
        except Exception as e:
            logging.warning(f"Could not store conversation: {e}")
        
        return response
    
    def _is_wake_word(self, text):
        """Check if text contains wake word"""
        wake_word = os.getenv('WAKE_WORD', 'jarvis')
        return wake_word.lower() in text.lower()
    
    def _remove_wake_word(self, text):
        """Remove wake word from command"""
        wake_word = os.getenv('WAKE_WORD', 'jarvis')
        text_lower = text.lower()
        # Remove if it starts with wake word, or if user says "hey jarvis ..."
        prefixes = [wake_word, f"hey {wake_word}", f"hello {wake_word}", f"ok {wake_word}", f"okay {wake_word}"]
        for p in prefixes:
            if text_lower.startswith(p):
                return text[len(p):].strip()
        return text

    def _is_sleep_command(self, text: str) -> bool:
        cmd = (text or "").lower()
        if any(phrase in cmd for phrase in ["jarvis sleep", "go to sleep", "sleep now", "sleep mode"]):
            return True
        return bool(re.search(r"\bsleep\b", cmd))

    def _is_wake_command(self, text: str) -> bool:
        cmd = (text or "").lower()
        if any(phrase in cmd for phrase in ["jarvis wake up", "wake up", "wake now", "jarvis awake"]):
            return True
        return bool(re.search(r"\bwake\b", cmd))

    def _should_open_browser(self, command: str) -> bool:
        if self.open_browser_on_questions:
            return True
        cmd = (command or "").lower()
        return any(kw in cmd for kw in ["search", "google", "bing", "duckduckgo", "open browser", "wikipedia"])

    async def _try_answer_forecast(self, command: str) -> Optional[dict]:
        if not self.industry_forecaster:
            return None
        try:
            result = await self.industry_forecaster.answer_query(command)
            if not result:
                return None
            return {
                "text": result.get("text"),
                "success": bool(result.get("success")),
                "source": "industry_forecast",
                "topic": "industry_forecast",
            }
        except Exception as e:
            logging.debug(f"Industry forecast failed: {e}")
            return None

    async def _try_answer_finance(self, command: str) -> Optional[dict]:
        if not self.finance:
            return None
        try:
            result = await self.finance.answer_query(command)
            if not result:
                return None
            if result.get("success") and result.get("text"):
                try:
                    await self.memory.store_knowledge(
                        topic=f"{result.get('symbol', '')} price",
                        information=result.get("text", ""),
                        source=result.get("source", "finance"),
                        confidence=0.7,
                    )
                except Exception:
                    pass
            return {
                "text": result.get("text"),
                "success": bool(result.get("success")),
                "source": result.get("source", "finance"),
                "topic": result.get("symbol"),
            }
        except Exception as e:
            logging.debug(f"Finance lookup failed: {e}")
            return None

    async def _try_answer_question(self, command: str, analysis: dict) -> Optional[dict]:
        cmd = (command or "").strip()
        cmd_lower = cmd.lower()
        short_request = bool(re.search(r"\b(short|brief|briefly|in short|summary|summarize)\b", cmd_lower))

        # A set of clear "question-like" prefixes
        question_prefixes = (
            "what ", "who ", "how ", "why ", "when ", "where ",
            "tell me", "define", "explain", "calculate", "solve"
        )

        # Special case: questions about Jarvis itself
        if any(p in cmd_lower for p in ["who are you", "what are you", "tell me about yourself", "what is your purpose", "why are you here"]):
            about = (
                "I'm Jarvis, your personal AI assistant running on your own computer. "
                "I listen to your voice, understand your questions, control apps, search the web in the background, "
                "solve problems, and speak answers back to you. I'm here to help you with information, automation, "
                "and creative tasks whenever you need me."
            )
            return {"text": about, "success": True, "source": "self_description", "topic": "jarvis"}

        coding_keywords = [
            "code", "program", "bug", "debug", "algorithm", "function",
            "implement", "optimize", "compile", "error", "stack trace",
            "in python", "in javascript", "in typescript", "in java", "in c++",
            "in c#", "in go", "in rust", "in php", "in ruby", "in swift",
        ]
        if analysis.get("intent") not in {"questions", "search_queries"} and not any(
            cmd_lower.startswith(p) for p in question_prefixes
        ) and not any(k in cmd_lower for k in coding_keywords):
            return None

        # Memory-based answers
        memory_reply = await self._handle_memory_questions(cmd_lower)
        if memory_reply:
            return {"text": memory_reply, "success": True, "source": "memory", "topic": self._extract_topic(cmd)}

        if "time" in cmd_lower:
            return {"text": f"The current time is {datetime.now().strftime('%I:%M %p')}.", "success": True, "source": "system", "topic": "time"}
        if "date" in cmd_lower or "day" in cmd_lower:
            return {"text": f"Today is {datetime.now().strftime('%A, %B %d, %Y')}.", "success": True, "source": "system", "topic": "date"}

        # Try problem solver for math/logic/system queries
        if self.problem_solver:
            try:
                solution = await self.problem_solver.solve_problem(cmd, context=await self.memory.get_context())
                formatted = self._format_solution(solution)
                if formatted:
                    return {"text": formatted, "success": True, "source": "solver", "topic": self._extract_topic(cmd)}
            except Exception as e:
                logging.debug(f"Problem solver failed: {e}")

        # Try web search for general informational questions
        if self.web_searcher:
            try:
                query = cmd_lower
                for prefix in (
                    "who is", "what is", "what are", "who are", "tell me about",
                    "define", "explain", "where is", "where are", "when is", "when was"
                ):
                    if query.startswith(prefix):
                        query = query[len(prefix):].strip()
                        break
                query = query.strip(" ?.")
                if query:
                    # Check cached knowledge first
                    cached = await self.memory.get_knowledge(query)
                    if cached:
                        return {"text": cached[0], "success": True, "source": "memory_knowledge", "topic": query}

                    # Always try a non-browser, background answer extraction
                    answer = await self.web_searcher.answer_query(
                        query,
                        engine=os.getenv("ANSWER_ENGINE", "duckduckgo"),
                        max_sentences=2 if short_request else int(os.getenv("ANSWER_MAX_SENTENCES", "4")),
                        max_chars=300 if short_request else int(os.getenv("ANSWER_MAX_CHARS", "600")),
                    )
                    if answer.get("success") and answer.get("answer"):
                        # Store knowledge for future reuse
                        try:
                            await self.memory.store_knowledge(query, answer["answer"], source="web", confidence=0.6)
                        except Exception:
                            pass
                        return {"text": answer["answer"], "success": True, "source": "web", "topic": query}

                    # Fallback to Wikipedia summary
                    wiki = await self.web_searcher.search_web(query, engine="wikipedia", max_results=1, open_browser=False)
                    summary = (wiki.get("wikipedia_summary") or {}).get("extract")
                    if summary:
                        try:
                            await self.memory.store_knowledge(query, summary, source="wikipedia", confidence=0.6)
                        except Exception:
                            pass
                        return {"text": summary, "success": True, "source": "wikipedia", "topic": query}

                    # Final fallback: use search result snippets if available (still background-only)
                    try:
                        results = await self.web_searcher.search_web(
                            query,
                            engine=os.getenv("ANSWER_ENGINE", "duckduckgo"),
                            max_results=3,
                            open_browser=False,
                        )
                        snippets = results.get("results") or []
                        for item in snippets:
                            desc = (item.get("description") or "").strip()
                            if desc:
                                try:
                                    await self.memory.store_knowledge(query, desc, source="search_snippet", confidence=0.4)
                                except Exception:
                                    pass
                                return {"text": desc, "success": True, "source": "search_snippet", "topic": query}
                    except Exception:
                        pass
            except Exception as e:
                logging.debug(f"Wikipedia lookup failed: {e}")

        # Fallback when we couldn't fetch info even after background attempts
        if analysis.get("intent") in {"questions", "search_queries"}:
            return {
                "text": "I couldn’t fetch a reliable answer from the sources I tried just now. You can ask me to open the results in your browser if you want to explore them manually.",
                "success": False,
                "source": "fallback",
                "topic": self._extract_topic(cmd),
            }

        return None

    def _extract_topic(self, command: str) -> str:
        text = (command or "").strip()
        lower = text.lower()

        # Remove common prefixes
        prefixes = [
            "explain", "define", "what is", "what are", "who is", "who are",
            "tell me about", "give me", "describe", "summarize"
        ]
        for p in prefixes:
            if lower.startswith(p):
                text = text[len(p):].strip()
                break

        # Remove length constraints
        text = re.sub(r"\b(in|within)\s+\d+\s+(words?|sentences?|lines?)\b", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(in short|briefly|short|quickly)\b", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\bplease\b", "", text, flags=re.IGNORECASE)
        text = text.strip(" .?;:!")
        return text

    def _should_use_llm(self, command: str, analysis: dict) -> bool:
        """Prefer LLM for coding, trading/market explanation, and broad knowledge."""
        cmd = (command or "").lower()
        coding = any(k in cmd for k in [
            "code", "program", "function", "implement", "algorithm", "debug", "script",
            "in python", "in javascript", "in java", "in c++", "in go", "in rust",
            "write code", "generate code", "solve coding", "syntax", "compile"
        ])
        trading = any(k in cmd for k in [
            "trading", "market", "equity", "stock market", "share price", "market value",
            "invest", "portfolio", "bullish", "bearish", "technical analysis", "forex", "crypto"
        ])
        return coding or trading or analysis.get("intent") in {"questions", "search_queries"}

    async def _get_recent_conversation_for_llm(self) -> list:
        """Return recent user/assistant turns for LLM context."""
        try:
            ctx = await self.memory.get_context()
            recent = ctx.get("recent_conversations") or []
            out = []
            for item in reversed(recent[:10]):
                if isinstance(item, dict):
                    u = item.get("user_input") or item.get("user")
                    a = item.get("assistant_response") or item.get("assistant")
                    if u:
                        out.append({"role": "user", "content": u})
                    if a:
                        out.append({"role": "assistant", "content": a})
                elif isinstance(item, (list, tuple)) and len(item) >= 2:
                    out.append({"role": "user", "content": str(item[0])})
                    out.append({"role": "assistant", "content": str(item[1])})
            return out
        except Exception:
            return []

    def _is_image_command(self, command: str) -> bool:
        cmd = (command or "").lower()
        if re.search(r"\b(image|picture|art)\b", cmd):
            return any(k in cmd for k in ["generate", "create", "make", "draw", "imagine", "show"])
        return cmd.startswith("image of ") or cmd.startswith("picture of ")

    def _extract_image_prompt(self, command: str) -> str:
        text = (command or "").strip()
        lower = text.lower()
        # Remove leading verbs
        text = re.sub(r"^(generate|create|make|draw|imagine|show)\s+", "", text, flags=re.IGNORECASE)
        # Remove 'image/picture/art of' phrases
        text = re.sub(r"\b(image|picture|art)\b", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\bof\b", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    async def _handle_image_command(self, command: str) -> str:
        if not self.nano_banana and not self.image_generator:
            return "I can't generate images right now — the image module isn't available."
        prompt = self._extract_image_prompt(command)
        if not prompt:
            return "Tell me what you want the image of."

        # Prefer Nano Banana generator when available
        if self.nano_banana and self.nano_banana.is_available():
            result = await self.nano_banana.generate_image(prompt=prompt)
            if result.get("success"):
                paths = result.get("image_paths") or []
                if paths:
                    return f"Done — I generated {len(paths)} images for '{prompt}'. Saved to: {paths[0]}"
                return f"Done — I generated an image for '{prompt}'."
            # Only fall back if explicitly allowed
            if os.getenv("IMAGE_FALLBACK_LOCAL", "0").strip().lower() not in {"1", "true", "yes", "y", "on"}:
                extra = f" (detail: {result.get('text')})" if result.get("text") else ""
                return f"I couldn't generate that image: {result.get('error', 'unknown error')}{extra}"

        # Fallback to existing generator
        if not self.image_generator:
            return "I can't generate images right now — no generator is configured."

        model = os.getenv("IMAGE_MODEL", "huggingface_sd").strip().lower()
        style = os.getenv("IMAGE_STYLE", "realistic").strip().lower()
        size = os.getenv("IMAGE_SIZE", "1024x1024").strip().lower()

        # If no API key, fall back to local generation
        if model == "huggingface_sd" and not getattr(self.image_generator, "huggingface_api_key", None):
            model = "local_pillow"

        result = await self.image_generator.generate_image(
            prompt=prompt,
            model=model,
            style=style,
            size=size,
            quality=os.getenv("IMAGE_QUALITY", "standard"),
        )
        if result.get("success"):
            paths = result.get("image_paths") or []
            if paths:
                return f"Done — I generated {len(paths)} images for '{prompt}'. Saved to: {paths[0]}"
            return f"Done — I generated an image for '{prompt}'."
        return f"I couldn't generate that image: {result.get('error', 'unknown error')}"

    def _is_email_command(self, command: str) -> bool:
        cmd = (command or "").strip().lower()
        if not cmd:
            return False
        if re.match(r"^(what|who|why|how|when|where|explain|define|tell me about)\b", cmd):
            return False

        explicit_patterns = [
            r"\b(send|compose|draft)\s+(an?\s+)?email\b",
            r"\b(check|read|show|open)\s+(my\s+)?inbox\b",
            r"\b(reply|reply to)\s+(an?\s+)?email\b",
            r"\bemail\s+[\w.+-]+@[\w-]+\.[\w.]+\b",
        ]
        return any(re.search(pattern, cmd) for pattern in explicit_patterns)

    async def _handle_email_command(self, command: str) -> str:
        if not self.email_automator:
            return "I can't handle email right now because the email module isn't available."

        if not self.email_automator.is_available():
            return "Email automation is available, but EMAIL_ADDRESS and EMAIL_PASSWORD are not configured."

        cmd = (command or "").strip()
        cmd_lower = cmd.lower()

        if any(phrase in cmd_lower for phrase in ["check inbox", "read inbox", "show inbox", "open inbox"]):
            limit_match = re.search(r"\b(\d+)\b", cmd_lower)
            limit = max(1, min(int(limit_match.group(1)), 20)) if limit_match else 5
            unread_only = "all" not in cmd_lower
            result = await self.email_automator.read_inbox(limit=limit, unread_only=unread_only)
            if not result.get("success"):
                return f"I couldn't read your inbox: {result.get('error', 'unknown error')}"

            messages = result.get("messages") or []
            if not messages:
                return "Your inbox looks clear right now."

            previews = []
            for item in messages[:3]:
                sender = (item.get("from") or "unknown sender").strip()
                subject = (item.get("subject") or "no subject").strip()
                previews.append(f"{sender} - {subject}")
            return f"I found {len(messages)} email(s). Latest: {'; '.join(previews)}"

        if "draft reply" in cmd_lower or "reply to email" in cmd_lower:
            subject = self._extract_field_value(cmd, "subject")
            body = self._extract_field_value(cmd, "body") or self._extract_field_value(cmd, "message")
            instruction = self._extract_field_value(cmd, "instruction") or "Write a professional reply"

            if not subject or not body:
                return "Tell me the original email using 'subject:' and 'body:' so I can draft the reply."

            result = await self.email_automator.draft_reply(
                original_subject=subject,
                original_body=body,
                instruction=instruction,
            )
            if result.get("success"):
                draft = self._truncate_response_text(result.get("draft", ""), 500)
                return f"Draft ready for '{result.get('subject', subject)}': {draft}"
            return f"I couldn't draft that reply: {result.get('error', 'unknown error')}"

        recipient_match = re.search(r'[\w.+-]+@[\w-]+\.[\w.]+', cmd)
        subject = self._extract_field_value(cmd, "subject")
        body = self._extract_field_value(cmd, "body") or self._extract_field_value(cmd, "message")
        if not subject:
            about_match = re.search(r"\babout\s+(.+?)(?=\s+(?:body|message)\s*:|$)", cmd, flags=re.IGNORECASE)
            if about_match:
                subject = about_match.group(1).strip(" .")

        if not recipient_match or not subject or not body:
            return "To send an email, tell me the address plus 'subject:' and 'body:'."

        result = await self.email_automator.send_email(
            to=recipient_match.group(0),
            subject=subject,
            body=body,
        )
        if result.get("success"):
            return f"Email sent to {recipient_match.group(0)} with subject '{subject}'."
        return f"I couldn't send that email: {result.get('error', 'unknown error')}"

    def _is_document_command(self, command: str) -> bool:
        cmd = (command or "").strip().lower()
        if not cmd:
            return False
        if re.match(r"^(what|who|why|how|when|where|explain|define|tell me about)\b", cmd):
            return False

        explicit_patterns = [
            r"\b(generate|create|make|write|export|save)\b.*\b(pdf|docx|doc|report|document|spreadsheet|excel|xlsx)\b",
            r"\breport\b.*\b(as|in|to)\s+(pdf|docx|doc|xlsx|excel)\b",
        ]
        return any(re.search(pattern, cmd) for pattern in explicit_patterns)

    async def _handle_document_command(self, command: str) -> str:
        if not self.doc_generator:
            return "I can't generate documents right now because the document module isn't available."

        fmt = self._extract_document_format(command)
        if fmt == "xlsx":
            sheet = self._extract_spreadsheet_request(command)
            if not sheet:
                return (
                    "For Excel generation, give me 'headers:' and 'rows:' details, for example "
                    "'create excel title: Sales headers: Month,Revenue rows: Jan,10|Feb,12'."
                )

            result = await self.doc_generator.generate_excel(
                title=sheet["title"],
                headers=sheet["headers"],
                rows=sheet["rows"],
            )
            if result.get("success"):
                return f"I created the Excel file at {result.get('path')}."
            return f"I couldn't generate that Excel file: {result.get('error', 'unknown error')}"

        topic = self._extract_document_topic(command)
        if not topic:
            return "Tell me the report topic, for example 'create a report on AI adoption as pdf'."

        result = await self.doc_generator.generate_report(topic, format=fmt)
        if result.get("success"):
            return f"I created the {fmt.upper()} document at {result.get('path')}."
        return f"I couldn't generate that {fmt.upper()} document: {result.get('error', 'unknown error')}"

    def _is_code_exec_command(self, command: str) -> bool:
        cmd = (command or "").strip().lower()
        if not cmd:
            return False
        if re.match(r"^(what|who|why|how|when|where|explain|define|tell me about)\b", cmd):
            return False

        if "```" in cmd:
            return True

        explicit_patterns = [
            r"^\s*(python|javascript|js|bash|powershell|ps1)\s*:",
            r"\b(run|execute)\b.*\b(code|script)\b",
            r"\b(run|execute)\b.*\b(python|javascript|js|bash|powershell|ps1)\b",
        ]
        return any(re.search(pattern, cmd) for pattern in explicit_patterns)

    async def _handle_code_exec_command(self, command: str) -> str:
        if not self.code_executor:
            return "I can't run code right now because the code execution module isn't available."

        language, code = self._extract_code_payload(command)
        if not code:
            return "Tell me the code to run, for example 'python: print(42)' or use a fenced code block."

        result = await self.code_executor.execute(code, language=language)
        stdout = self._truncate_response_text((result.get("stdout") or "").strip(), 500)
        stderr = self._truncate_response_text((result.get("stderr") or "").strip(), 500)

        if result.get("success"):
            if stdout:
                return f"{language.title()} code ran successfully. Output: {stdout}"
            if stderr:
                return f"{language.title()} code finished with notes: {stderr}"
            return f"{language.title()} code ran successfully with no output."

        error_text = stderr or result.get("error") or "unknown error"
        return f"{language.title()} code execution failed: {error_text}"

    def _extract_field_value(self, command: str, field: str) -> Optional[str]:
        pattern = rf"\b{re.escape(field)}\s*:\s*(.+?)(?=\s+\w+\s*:|$)"
        match = re.search(pattern, command, flags=re.IGNORECASE | re.DOTALL)
        if not match:
            return None
        value = match.group(1).strip().strip("\"'")
        return value or None

    def _extract_document_format(self, command: str) -> str:
        cmd = (command or "").lower()
        if any(token in cmd for token in ["xlsx", "excel", "spreadsheet"]):
            return "xlsx"
        if "docx" in cmd or re.search(r"\bdoc\b", cmd):
            return "docx"
        return "pdf"

    def _extract_document_topic(self, command: str) -> str:
        text = (command or "").strip()

        topic_match = re.search(
            r"\b(?:about|on|for)\s+(.+?)(?=\s+\b(?:as|in|to)\b\s+(?:pdf|docx|doc|xlsx|excel)\b|$)",
            text,
            flags=re.IGNORECASE,
        )
        if topic_match:
            return topic_match.group(1).strip(" .")

        cleaned = re.sub(
            r"\b(generate|create|make|write|export|save)\b",
            "",
            text,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(
            r"\b(pdf|docx|doc|report|document|spreadsheet|excel|xlsx)\b",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\b(as|in|to)\b\s*$", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" .:-")
        return cleaned

    def _extract_spreadsheet_request(self, command: str) -> Optional[dict]:
        headers_text = self._extract_field_value(command, "headers")
        rows_text = self._extract_field_value(command, "rows")
        if not headers_text or not rows_text:
            return None

        headers = [item.strip() for item in headers_text.split(",") if item.strip()]
        if not headers:
            return None

        rows = []
        for raw_row in rows_text.split("|"):
            cells = [item.strip() for item in raw_row.split(",")]
            if not any(cells):
                continue
            if len(cells) < len(headers):
                cells.extend([""] * (len(headers) - len(cells)))
            rows.append(cells[: len(headers)])

        if not rows:
            return None

        title = self._extract_field_value(command, "title") or "Spreadsheet"
        return {"title": title, "headers": headers, "rows": rows}

    def _extract_code_payload(self, command: str) -> tuple[str, str]:
        text = (command or "").strip()

        fence_match = re.search(r"```([a-zA-Z0-9_+-]*)\s*\n(.*?)```", text, flags=re.DOTALL)
        if fence_match:
            language = self._normalize_code_language(fence_match.group(1) or "python")
            return language, fence_match.group(2).strip()

        prefix_match = re.match(
            r"^\s*(python|javascript|js|bash|powershell|ps1)\s*:\s*(.+)$",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if prefix_match:
            return self._normalize_code_language(prefix_match.group(1)), prefix_match.group(2).strip()

        action_match = re.match(
            r"^\s*(?:run|execute)\s+(?:this\s+)?(?:(python|javascript|js|bash|powershell|ps1)\s+)?(?:code|script)\s*:\s*(.+)$",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if action_match:
            language = self._normalize_code_language(action_match.group(1) or "python")
            return language, action_match.group(2).strip()

        fallback_match = re.match(
            r"^\s*(?:run|execute)\s+(python|javascript|js|bash|powershell|ps1)\s+(.+)$",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if fallback_match:
            return self._normalize_code_language(fallback_match.group(1)), fallback_match.group(2).strip()

        return "python", ""

    def _normalize_code_language(self, language: str) -> str:
        lang = (language or "python").strip().lower()
        aliases = {
            "js": "javascript",
            "ps1": "powershell",
        }
        return aliases.get(lang, lang)

    def _truncate_response_text(self, text: str, limit: int = 500) -> str:
        if not text:
            return ""
        if len(text) <= limit:
            return text
        return text[: limit - 3].rstrip() + "..."

    def _should_style_response(self, response: str, info_success: bool) -> bool:
        if not response:
            return False
        if not info_success and self._is_generic_response(response):
            return False
        if self._is_generic_response(response):
            return False
        return True

    def _is_generic_response(self, response: str) -> bool:
        resp = (response or "").lower()
        generic_phrases = [
            "i'll take care of that",
            "let me think",
            "one sec",
            "i got you",
            "i'll handle that",
            "looking it up",
            "considering your question",
        ]
        return any(p in resp for p in generic_phrases)

    def _is_valid_topic(self, topic: str) -> bool:
        if not topic:
            return False
        topic = topic.strip().lower()
        if len(topic) < 4:
            return False
        if topic in {"can you", "please", "mic unavailable"}:
            return False
        if len(topic.split()) == 1 and topic in {"it", "this", "that"}:
            return False
        return True

    def _add_funny_tone(self, response: str, command: str, topic: Optional[str] = None) -> str:
        if not response:
            return response
        if os.getenv("FUN_MODE", "1").strip().lower() not in {"1", "true", "yes", "y", "on"}:
            return response

        topic = topic or self._extract_topic(command)
        openers = [
            "Alright, quick version:",
            "Here you go, snack-size edition:",
            "Got you. Short and sweet:",
            "Okay, fast take:",
        ]
        if self._is_valid_topic(topic):
            openers.append(f"Alright, {topic} in a nutshell:")

        opener = random.choice(openers)
        return f"{opener} {response}"

    def _add_topic_suggestions(self, response: str, command: str, topic: Optional[str] = None) -> str:
        if not response:
            return response
        if os.getenv("SUGGESTIONS_ON_TOPIC", "1").strip().lower() not in {"1", "true", "yes", "y", "on"}:
            return response

        topic = topic or self._extract_topic(command)
        if not self._is_valid_topic(topic):
            return response

        suggestions = [
            f"Want a quick example of {topic}?",
            f"I can also break down the key steps of {topic}.",
            f"If you want, I can explain {topic} with an analogy.",
        ]
        suggestion = random.choice(suggestions)
        return f"{response} {suggestion}"

    async def _handle_memory_questions(self, cmd_lower: str) -> Optional[str]:
        prefs = await self.memory.get_user_preferences()
        if any(p in cmd_lower for p in ["what's my name", "what is my name", "do you know my name", "who am i"]):
            name = prefs.get("name") or prefs.get("username")
            if name:
                return f"Your name is {name}."
        if any(p in cmd_lower for p in ["what do you remember", "what have we talked about", "summarize our conversation", "recap"]):
            summaries = await self.memory.get_recent_summaries(limit=5)
            if summaries:
                return "Here's a quick recap: " + " | ".join(summaries[:5])
            return "I don't have much history yet."
        if "remember" in cmd_lower and "about" in cmd_lower:
            topic = cmd_lower.split("about", 1)[1].strip(" ?.")
            if topic:
                summaries = await self.memory.get_recent_summaries(limit=20)
                hits = [s for s in summaries if topic in s.lower()]
                if hits:
                    return "Here's what I remember: " + " | ".join(hits[:3])
        return None

    def _format_solution(self, solution: dict) -> Optional[str]:
        if not solution or not solution.get("success"):
            return None

        sol_type = solution.get("type")
        max_len = int(os.getenv("MAX_SPOKEN_CHARS", "400"))

        def truncate(text: str) -> str:
            if len(text) <= max_len:
                return text
            return text[: max_len - 3].rstrip() + "..."

        if sol_type == "mathematical":
            items = solution.get("solutions") or {}
            if not items:
                return None
            parts = [f"{k} = {v}" for k, v in items.items()]
            return truncate("Results: " + "; ".join(parts))

        if sol_type == "coding":
            code = solution.get("solution") or ""
            if code:
                print(code)
                return "Got it — I generated the code. Check the console output."
            return None

        if sol_type == "logical":
            sol = solution.get("solution")
            if isinstance(sol, dict):
                return truncate("Logical result: " + json.dumps(sol))
            if sol:
                if isinstance(sol, str) and sol.lower().startswith("applied"):
                    return None
                return truncate(str(sol))
            return None

        if sol_type == "system":
            recs = solution.get("recommendations") or []
            if recs:
                return truncate("Suggestions: " + "; ".join(recs[:3]))
            return None

        if sol_type == "quantum":
            sol = solution.get("solution") or {}
            if isinstance(sol, dict) and sol:
                return truncate("Summary: " + "; ".join([f"{k}: {v}" for k, v in sol.items()]))
            return None

        if sol_type == "general":
            return None

        return None

    async def _get_response_constraints(self, command: str) -> Optional[dict]:
        """Parse per-request response constraints and persist if asked."""
        cmd = (command or "").lower()
        constraints = {}

        # Word count
        m = re.search(r"\b(in|within)\s+(\d+)\s+words?\b", cmd)
        if m:
            constraints = {"mode": "words", "count": int(m.group(2))}

        # Sentence count
        m = re.search(r"\b(in|within)\s+(\d+)\s+sentences?\b", cmd)
        if m:
            constraints = {"mode": "sentences", "count": int(m.group(2))}

        # Line count
        m = re.search(r"\b(in|within)\s+(\d+)\s+lines?\b", cmd)
        if m:
            constraints = {"mode": "lines", "count": int(m.group(2))}

        if re.search(r"\b(short|brief|briefly|in short)\b", cmd):
            constraints = {"mode": "short", "count": 2}

        if not constraints:
            prefs = await self.memory.get_user_preferences()
            saved = prefs.get("response_constraints")
            return saved if isinstance(saved, dict) else None

        if any(k in cmd for k in ["always", "from now on", "every time"]):
            await self.memory.set_user_preference("response_constraints", constraints, category="response")

        return constraints

    def _apply_response_constraints(self, text: str, constraints: dict) -> str:
        if not text or not constraints:
            return text
        # Avoid mangling code blocks
        if "```" in text:
            return text

        mode = constraints.get("mode")
        count = int(constraints.get("count", 0) or 0)

        if mode == "words" and count > 0:
            words = text.split()
            return " ".join(words[:count]).strip()
        if mode == "sentences" and count > 0:
            sentences = re.split(r"(?<=[.!?])\s+", text.strip())
            return " ".join(sentences[:count]).strip()
        if mode == "lines" and count > 0:
            sentences = re.split(r"(?<=[.!?])\s+", text.strip())
            lines = sentences[:count]
            return "\n".join(line.strip() for line in lines if line.strip())
        if mode == "short":
            sentences = re.split(r"(?<=[.!?])\s+", text.strip())
            return " ".join(sentences[:2]).strip()
        return text

    async def _learn_user_facts(self, command: str) -> None:
        """Extract simple user facts/preferences from the command."""
        cmd = (command or "").strip()

        patterns = [
            (r"\bmy name is ([a-zA-Z][a-zA-Z\s\-']+)", "name"),
            (r"\bcall me ([a-zA-Z][a-zA-Z\s\-']+)", "name"),
            (r"\bi am ([a-zA-Z][a-zA-Z\s\-']+)", "name"),
            (r"\bmy favorite (\w+) is ([a-zA-Z0-9\s\-']+)", "favorite"),
            (r"\bi like ([a-zA-Z0-9\s\-']+)", "likes"),
            (r"\bi live in ([a-zA-Z0-9\s\-']+)", "location"),
        ]

        for pattern, key in patterns:
            m = re.search(pattern, cmd, flags=re.IGNORECASE)
            if m:
                value = m.group(1).strip() if key != "favorite" else f"{m.group(1)}: {m.group(2).strip()}"
                await self.memory.set_user_preference(key, value, category="user")
                break

    def _summarize_exchange(self, command: str, response: str) -> str:
        """Create a compact summary of the exchange."""
        if not command:
            return ""
        summary = f"User: {command}. Jarvis: {response}"
        words = summary.split()
        max_words = int(os.getenv("SUMMARY_MAX_WORDS", "30"))
        if len(words) > max_words:
            summary = " ".join(words[:max_words]).rstrip() + "..."
        return summary

    def _merge_action_feedback(self, response: str, action_results: list) -> str:
        parts = []
        for res in action_results:
            action = res.get("action")
            target = res.get("target") or ""
            if res.get("success"):
                if action == "open_application":
                    parts.append(f"Opened {target}.")
                elif action == "close_application":
                    parts.append(f"Closed {target}.")
                elif action in {"web_search", "information_retrieval"}:
                    parts.append(f"Opened search results for {target}.")
                elif action == "play_media":
                    parts.append(f"Opened media results for {target}.")
                elif action == "task_automation":
                    parts.append(f"Ran automation {target}.")
                else:
                    parts.append(f"Done: {action}.")
            else:
                error = res.get("error", "failed")
                if target:
                    parts.append(f"Could not {action} {target}: {error}.")
                else:
                    parts.append(f"Action {action} failed: {error}.")

        summary = " ".join(p for p in parts if p)
        if not summary:
            return response
        if response and not response.endswith((".", "!", "?")):
            response = response + "."
        return f"{response} {summary}".strip()

    def _match_automation_template(self, command: str) -> Optional[str]:
        if not self.automator or not getattr(self.automator, "automation_templates", None):
            return None
        cmd = (command or "").lower()
        for template in self.automator.automation_templates.keys():
            readable = template.replace("_", " ")
            if template in cmd or readable in cmd:
                return template
        return None

    async def _execute_actions(self, actions, analysis):
        """Run side-effectful actions based on the decision engine output."""
        results = []
        entities = analysis.get("entities") or {}

        for action in actions:
            try:
                if action == "open_application":
                    apps = entities.get("applications") or []
                    for app in apps[:3]:
                        res = await self.automator.open_application(app_name=app)
                        results.append({"action": action, "target": app, "success": res.get("success", True), "error": res.get("error")})

                elif action == "close_application":
                    apps = entities.get("applications") or []
                    for app in apps[:3]:
                        res = await self.automator.close_application(app_name=app)
                        results.append({"action": action, "target": app, "success": res.get("success", True), "error": res.get("error")})

                elif action in {"web_search", "information_retrieval"}:
                    query = entities.get("search_query") or analysis.get("original_command")
                    if query:
                        res = await self.automator.web_search(query)
                        results.append({"action": action, "target": query, "success": res.get("success", False), "error": res.get("error")})
                        # If web search performed, no further actions needed for information intent
                        continue

                elif action == "system_control" and entities.get("applications"):
                    app = entities["applications"][0]
                    if "close" in (analysis.get("original_command") or ""):
                        res = await self.automator.close_application(app_name=app)
                    else:
                        res = await self.automator.open_application(app_name=app)
                    results.append({"action": action, "target": app, "success": res.get("success", True), "error": res.get("error")})

                elif action == "play_media":
                    query = entities.get("media_query") or entities.get("search_query") or analysis.get("original_command")
                    if query:
                        res = await self.automator.play_media(query)
                        results.append({"action": action, "target": query, "success": res.get("success", False), "error": res.get("error")})

                elif action == "task_automation":
                    template = entities.get("automation_name") or self._match_automation_template(analysis.get("original_command", ""))
                    if template:
                        res = await self.automator.execute_automation(template)
                        results.append({"action": action, "target": template, "success": res.get("success", False), "error": res.get("error")})
                    else:
                        results.append({"action": action, "target": None, "success": False, "error": "no matching automation"})

                elif action == "scheduling":
                    results.append({"action": action, "target": None, "success": False, "error": "scheduling not implemented"})

                elif action == "generate_response":
                    continue

                else:
                    results.append({"action": action, "target": None, "success": False, "error": "unsupported action"})

            except Exception as e:
                logging.exception(f"Action execution failed: {action}")
                results.append({"action": action, "target": None, "success": False, "error": str(e)})

        return results

    # ---- Handlers for Phase 3 Automation Intents ----

    def _is_email_command(self, command: str) -> bool:
        return bool(re.search(r"\b(email|mail|send a message to|inbox)\b", command, re.IGNORECASE))

    async def _handle_email_command(self, command: str) -> str:
        if not self.email_automator:
            return "Email automation module is not loaded."
        
        # Simple extraction for demo purposes; real system would use LLM for this
        if "read" in command or "inbox" in command:
            res = await self.email_automator.read_inbox(limit=3)
            if not res.get("success"):
                return f"Failed to read emails: {res.get('error')}"
            msgs = res.get("messages", [])
            if not msgs:
                return "Your inbox is empty."
            text = "Here are your recent emails:\n"
            for m in msgs:
                text += f"- From {m.get('from', 'Unknown')}: {m.get('subject', 'No Subject')}\n"
            return text
        
        return "I heard an email command, but I need more details to draft or send it."

    def _is_document_command(self, command: str) -> bool:
        return bool(re.search(r"\b(generate|create|make)\s+(pdf|doc|report|spreadsheet)\b", command, re.IGNORECASE))

    async def _handle_document_command(self, command: str) -> str:
        if not self.doc_generator:
            return "Document generation module is not loaded."
        
        topic_match = re.search(r"(?:about|on|for)\s+(.+)", command, re.IGNORECASE)
        topic = topic_match.group(1) if topic_match else "General Report"
        
        res = await self.doc_generator.generate_report(topic=topic, format="pdf", max_words=300)
        if res.get("success"):
            return f"I've generated the document and saved it to: {res.get('path')}"
        return f"Failed to generate document: {res.get('error')}"

    def _is_code_exec_command(self, command: str) -> bool:
        return bool(re.search(r"\b(run|execute)\s+(code|script|python)\b", command, re.IGNORECASE))

    async def _handle_code_exec_command(self, command: str) -> str:
        if not self.code_executor:
            return "Code execution module is not loaded."
        return "I can execute code, but I need the exact snippet provided via the CLI '/run' or similar interface."

    async def _open_in_browser(self, url: str) -> bool:
        """Open a URL in the default browser (visible)."""
        try:
            if sys.platform == "win32":
                os.startfile(url)
            else:
                webbrowser.open(url)
            return True
        except Exception as e:
            logging.error(f"Browser open failed: {e}")
            return False

    async def shutdown(self):
        """Shutdown system"""
        self.is_active = False
        print("\n🛑 JARVIS shutdown complete")
        try:
            self.automator.cleanup()
        except Exception:
            pass
        try:
            self.speaker.shutdown()
        except Exception:
            pass
        try:
            self.memory.close()
        except Exception:
            pass

async def main():
    """Main entry point"""
    jarvis = JARVIS()
    
    try:
        # Initialize systems
        await jarvis.initialize()
        
        # Start main loop
        await jarvis.main_loop()
        
    except KeyboardInterrupt:
        print("\n🛑 Shutdown requested...")
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        await jarvis.shutdown()

if __name__ == "__main__":
    # Check if we're in the right directory
    current_dir = os.path.dirname(os.path.abspath(__file__))
    print(f"📁 Running from: {current_dir}")
    
    # Run the application
    asyncio.run(main())