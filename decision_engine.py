import asyncio
import json
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional
from enum import Enum
import re


class DecisionType(Enum):
    DIRECT_ACTION = "direct_action"
    ANALYSIS_NEEDED = "analysis_needed"
    CONVERSATIONAL = "conversational"
    COMPLEX_TASK = "complex_task"


class DecisionEngine:
    """
    Compact but powerful decision engine for JARVIS
    Handles independent thinking, command analysis, and response formulation
    """

    def __init__(self, memory_manager):
        self.memory = memory_manager
        self.thinking_patterns = self._load_thinking_patterns()
        self.conversation_context = []
        self.max_context_length = 10

    def _load_thinking_patterns(self) -> Dict:
        """Load thinking patterns and decision rules"""
        return {
            "greetings": {
                "patterns": [r"hello", r"hi", r"hey", r"good morning", r"good afternoon"],
                "response_type": DecisionType.CONVERSATIONAL,
                "priority": 1
            },
            "system_control": {
                "patterns": [r"open", r"close", r"start", r"stop", r"launch"],
                "response_type": DecisionType.DIRECT_ACTION,
                "priority": 3
            },
            "media_control": {
                "patterns": [r"play", r"pause", r"volume", r"mute", r"youtube"],
                "response_type": DecisionType.DIRECT_ACTION,
                "priority": 3
            },
            "search_queries": {
                "patterns": [r"search", r"google", r"find", r"look up"],
                "response_type": DecisionType.DIRECT_ACTION,
                "priority": 2
            },
            "content_creation": {
                "patterns": [r"write", r"content", r"create", r"compose"],
                "response_type": DecisionType.COMPLEX_TASK,
                "priority": 3
            },
            "questions": {
                "patterns": [r"what", r"how", r"why", r"when", r"where", r"who", r"can you", r"tell me", r"explain", r"define"],
                "response_type": DecisionType.ANALYSIS_NEEDED,
                "priority": 2
            },
            "automation": {
                "patterns": [r"automate", r"schedule", r"remind", r"task"],
                "response_type": DecisionType.COMPLEX_TASK,
                "priority": 4
            },
            "email": {
                "patterns": [r"email", r"mail", r"send.*message", r"inbox", r"compose", r"reply.*to"],
                "response_type": DecisionType.COMPLEX_TASK,
                "priority": 4
            },
            "document": {
                "patterns": [r"generate.*(?:pdf|doc|report|document|spreadsheet|excel)",
                             r"create.*(?:pdf|doc|report|document|spreadsheet|excel)",
                             r"make.*(?:pdf|doc|report|document|spreadsheet|excel)"],
                "response_type": DecisionType.COMPLEX_TASK,
                "priority": 4
            },
            "data_analysis": {
                "patterns": [r"analyze.*data", r"process.*csv", r"chart", r"pipeline",
                             r"aggregate", r"etl", r"transform.*data"],
                "response_type": DecisionType.COMPLEX_TASK,
                "priority": 4
            },
            "code_execution": {
                "patterns": [r"run.*code", r"execute.*(?:script|python|javascript|code)",
                             r"eval", r"repl"],
                "response_type": DecisionType.DIRECT_ACTION,
                "priority": 3
            },
            "api_call": {
                "patterns": [r"api", r"http.*request", r"rest", r"graphql", r"endpoint"],
                "response_type": DecisionType.COMPLEX_TASK,
                "priority": 3
            }
        }

    async def analyze_command(self, command: str) -> Dict[str, Any]:
        """
        Analyze command and determine intent, type, and required actions
        """
        try:
            command = command.lower().strip()

            # Store in conversation context
            self._update_context(f"user: {command}")

            analysis = {
                "original_command": command,
                "intent": "unknown",
                "decision_type": DecisionType.CONVERSATIONAL,
                "confidence": 0.0,
                "entities": {},
                "required_actions": [],
                "needs_clarification": False,
                "context_aware": False
            }

            # Pattern matching for intent detection
            detected_intents = []
            for intent, rules in self.thinking_patterns.items():
                for pattern in rules["patterns"]:
                    if re.search(pattern, command):
                        detected_intents.append({
                            "intent": intent,
                            "type": rules["response_type"],
                            "priority": rules["priority"]
                        })

            # Determine primary intent
            if detected_intents:
                primary_intent = max(detected_intents, key=lambda x: x["priority"])
                analysis["intent"] = primary_intent["intent"]
                analysis["decision_type"] = primary_intent["type"]
                analysis["confidence"] = 0.8

            # Entity extraction
            analysis["entities"] = await self._extract_entities(command)

            # Context awareness
            analysis["context_aware"] = await self._check_context_relevance(command)

            # Action planning
            analysis["required_actions"] = await self._plan_actions(command, analysis)

            # Learning from interaction
            await self._learn_from_command(command, analysis)

            return analysis

        except Exception as e:
            logging.error(f"Error in decision_engine analyze_command: {e}")
            return {
                "original_command": command,
                "intent": "unknown",
                "decision_type": DecisionType.CONVERSATIONAL,
                "confidence": 0.0,
                "entities": {},
                "required_actions": [],
                "needs_clarification": False,
                "context_aware": False
            }

    async def _extract_entities(self, command: str) -> Dict[str, Any]:
        """Extract key entities from command"""
        entities = {}

        # Extract applications
        app_pattern = r"(?:open|close|start|launch)\s+(.+)"
        app_match = re.search(app_pattern, command)
        if app_match:
            apps_text = app_match.group(1)
            # Trim polite suffixes
            for tail in [" please", " for me", " now", " right now"]:
                apps_text = apps_text.replace(tail, "")
            # Split multiple apps
            parts = re.split(r"\s+(?:and|then)\s+|,", apps_text)
            apps = [p.strip() for p in parts if p.strip()]
            apps = [
                a for a in apps
                if not any(k in a for k in ("search", "find", "look up", "play"))
            ]
            if apps:
                entities["applications"] = apps

        # Extract search queries
        search_pattern = r"(?:search|google|find)\s+(.+)"
        search_match = re.search(search_pattern, command)
        if search_match:
            entities["search_query"] = search_match.group(1)

        # Extract content topics
        content_pattern = r"(?:write|content|create)\s+(.+)"
        content_match = re.search(content_pattern, command)
        if content_match:
            entities["content_topic"] = content_match.group(1)

        # Extract media
        media_pattern = r"(?:play)\s+(.+)"
        media_match = re.search(media_pattern, command)
        if media_match:
            entities["media_query"] = media_match.group(1)

        # Extract time references
        time_pattern = r"(?:at\s+)?(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)"
        time_match = re.search(time_pattern, command)
        if time_match:
            entities["time_reference"] = time_match.group(1)

        # Extract automation name
        if re.search(r"(automation|workflow|routine|schedule)", command):
            auto_match = re.search(r"(?:run|execute|start|automate)\s+(.+)", command)
            if auto_match:
                entities["automation_name"] = auto_match.group(1).strip()

        # Extract email addresses
        email_matches = re.findall(r'[\w.+-]+@[\w-]+\.[\w.]+', command)
        if email_matches:
            entities["email_addresses"] = email_matches

        # Extract file paths (Windows and Unix)
        path_matches = re.findall(r'(?:[A-Za-z]:\\[\w\\. -]+|/[\w/. -]+\.\w+)', command)
        if path_matches:
            entities["file_paths"] = path_matches

        # Extract URLs
        url_matches = re.findall(r'https?://[^\s]+', command)
        if url_matches:
            entities["urls"] = url_matches

        # Extract document format
        fmt_match = re.search(r'(?:as|in|to)\s+(pdf|docx|doc|xlsx|excel|csv|json)', command)
        if fmt_match:
            entities["document_format"] = fmt_match.group(1)

        return entities

    async def _check_context_relevance(self, command: str) -> bool:
        """Check if command relates to previous context"""
        if len(self.conversation_context) < 2:
            return False

        recent_context = " ".join(self.conversation_context[-3:])

        # Simple context matching
        context_words = set(recent_context.lower().split())
        command_words = set(command.lower().split())

        common_words = context_words.intersection(command_words)
        return len(common_words) > 2

    async def _plan_actions(self, command: str, analysis: Dict) -> List[str]:
        """Plan required actions based on command analysis"""
        actions = []

        if analysis["intent"] == "system_control":
            if "open" in command:
                actions.append("open_application")
            elif "close" in command:
                actions.append("close_application")

        elif analysis["intent"] == "media_control":
            if "play" in command:
                actions.append("play_media")
            elif "volume" in command or "mute" in command:
                actions.append("system_control")

        elif analysis["intent"] == "search_queries":
            if "google" in command:
                actions.append("web_search")
            else:
                actions.append("information_retrieval")

        elif analysis["intent"] == "questions":
            # Only trigger a web search for explicit search phrasing
            if any(k in command for k in ["search", "google", "bing", "duckduckgo", "wikipedia", "look up"]):
                actions.append("web_search")
            actions.append("generate_response")

        elif analysis["intent"] == "content_creation":
            actions.append("content_generation")
            actions.append("file_management")

        elif analysis["intent"] == "automation":
            actions.append("task_automation")
            actions.append("scheduling")

        # Always include response generation
        actions.append("generate_response")

        return actions

    async def formulate_response(self, command: str, analysis: Dict, context: Dict = None) -> str:
        """
        Formulate intelligent response based on analysis and context
        """
        context = context or {}
        command_lower = (command or "").lower().strip()

        # Concrete responses for common info requests (so it feels responsive)
        if "time" in command_lower:
            return f"The current time is {datetime.now().strftime('%I:%M %p')}."
        if "date" in command_lower or "day" in command_lower:
            return f"Today is {datetime.now().strftime('%A, %B %d, %Y')}."

        # Base response templates
        response_templates = {
            "greetings": [
                "Hey! What's up?",
                "Hi! What can I do for you?",
                "Yo! How can I help?"
            ],
            "system_control": [
                "On it.",
                "Got it — doing that now.",
                "Alright, handling that."
            ],
            "media_control": [
                "Sure — playing it.",
                "Okay, adjusting that.",
                "Got it, media coming up."
            ],
            "search_queries": [
                "Let me check that real quick.",
                "Looking it up.",
                "Give me a sec — I'll find that."
            ],
            "content_creation": [
                "Cool, I'll whip that up.",
                "Got it — writing that now.",
                "Alright, making that for you."
            ],
            "questions": [
                "Let me think.",
                "One sec, I got you.",
                "Alright, here's what I found."
            ],
            "automation": [
                "Nice — setting that automation up.",
                "Got it, automating that.",
                "Cool, I'll set that up."
            ]
        }

        # Select base response
        intent = analysis["intent"]
        base_responses = response_templates.get(intent, ["I'll take care of that."])

        import random
        base_response = random.choice(base_responses)

        # Add context-aware enhancements
        if analysis["context_aware"] and len(self.conversation_context) > 1:
            base_response = f"Continuing from our discussion, {base_response.lower()}"

        # Add personalization from memory
        user_prefs = await self.memory.get_user_preferences()
        if user_prefs.get("conversation_style") == "detailed":
            base_response = f"{base_response} I'll provide detailed updates as I proceed."

        # Add a casual follow-up sometimes to keep it conversational
        if user_prefs.get("conversation_style", "casual") == "casual":
            follow_ups = [
                "Need anything else?",
                "Want me to go deeper?",
                "Should I keep going?",
                "Want a quick example?",
            ]
            if random.random() < 0.35 and intent in {"greetings", "questions", "content_creation"}:
                base_response = f"{base_response} {random.choice(follow_ups)}"

        # Store response in context
        self._update_context(f"jarvis: {base_response}")

        return base_response

    async def complex_decision_making(self, scenario: Dict) -> Dict[str, Any]:
        """
        Handle complex decision-making scenarios
        """
        decision = {
            "scenario": scenario.get("type", "unknown"),
            "decision": "proceed",
            "reasoning": "",
            "confidence": 0.7,
            "alternative_actions": [],
            "risks": []
        }

        scenario_type = scenario.get("type")

        if scenario_type == "conflict_resolution":
            decision.update(await self._resolve_conflicts(scenario))
        elif scenario_type == "resource_allocation":
            decision.update(await self._allocate_resources(scenario))
        elif scenario_type == "priority_assessment":
            decision.update(await self._assess_priorities(scenario))
        elif scenario_type == "risk_evaluation":
            decision.update(await self._evaluate_risks(scenario))

        return decision

    async def _resolve_conflicts(self, scenario: Dict) -> Dict[str, Any]:
        """Resolve conflicting commands or tasks"""
        conflicts = scenario.get("conflicts", [])

        if not conflicts:
            return {"decision": "proceed", "reasoning": "No conflicts detected"}

        # Simple conflict resolution: prioritize by recency and importance
        prioritized = sorted(conflicts, key=lambda x: (
            x.get("priority", 1),
            x.get("timestamp", 0)
        ), reverse=True)

        return {
            "decision": "execute_highest_priority",
            "reasoning": f"Resolved {len(conflicts)} conflicts by priority",
            "selected_action": prioritized[0]
        }

    async def _allocate_resources(self, scenario: Dict) -> Dict[str, Any]:
        """Allocate system resources efficiently"""
        available_resources = scenario.get("available_resources", {})
        requested_resources = scenario.get("requested_resources", {})

        allocation = {}
        reasoning = []

        for resource, requested in requested_resources.items():
            available = available_resources.get(resource, 0)
            if available >= requested:
                allocation[resource] = requested
                reasoning.append(f"Allocated {requested} {resource}")
            else:
                allocation[resource] = available
                reasoning.append(f"Partially allocated {available} {resource} (requested: {requested})")

        return {
            "decision": "allocate_partial" if any(available_resources.get(k, 0) < v
                        for k, v in requested_resources.items()) else "allocate_full",
            "reasoning": "; ".join(reasoning),
            "allocation": allocation
        }

    async def _assess_priorities(self, scenario: Dict) -> Dict[str, Any]:
        """Assess and prioritize tasks"""
        tasks = scenario.get("tasks", [])

        if not tasks:
            return {"decision": "no_action", "reasoning": "No tasks to prioritize"}

        # Simple priority calculation
        for task in tasks:
            priority_score = 0
            priority_score += task.get("urgency", 0) * 3
            priority_score += task.get("importance", 0) * 2
            priority_score += task.get("user_preference", 0)
            task["calculated_priority"] = priority_score

        prioritized_tasks = sorted(tasks, key=lambda x: x["calculated_priority"], reverse=True)

        return {
            "decision": "execute_prioritized",
            "reasoning": f"Prioritized {len(tasks)} tasks",
            "priority_order": [t["id"] for t in prioritized_tasks],
            "highest_priority": prioritized_tasks[0]
        }

    async def _evaluate_risks(self, scenario: Dict) -> Dict[str, Any]:
        """Evaluate risks of proposed action"""
        action = scenario.get("action", {})
        potential_risks = scenario.get("potential_risks", [])

        if not potential_risks:
            return {"decision": "proceed", "reasoning": "No significant risks identified"}

        # Simple risk assessment
        total_risk_score = sum(risk.get("severity", 0) * risk.get("likelihood", 0)
                              for risk in potential_risks)

        if total_risk_score > 0.7:
            decision = "abort"
            reasoning = "High risk detected"
        elif total_risk_score > 0.3:
            decision = "proceed_with_caution"
            reasoning = "Moderate risk, proceeding carefully"
        else:
            decision = "proceed"
            reasoning = "Low risk, safe to proceed"

        return {
            "decision": decision,
            "reasoning": reasoning,
            "risk_score": total_risk_score,
            "major_risks": [r for r in potential_risks if r.get("severity", 0) > 0.5]
        }

    def _update_context(self, message: str):
        """Update conversation context"""
        self.conversation_context.append(message)
        # Keep context manageable
        if len(self.conversation_context) > self.max_context_length:
            self.conversation_context = self.conversation_context[-self.max_context_length:]

    async def _learn_from_command(self, command: str, analysis: Dict):
        """Learn from command patterns for future improvements"""
        # Store successful patterns
        if analysis["confidence"] > 0.7:
            await self.memory.store_pattern(
                pattern_type=analysis["intent"],
                command_template=command,
                success_rate=1.0
            )

    async def get_thinking_process(self, command: str) -> List[str]:
        """
        Return the thinking process for transparency
        """
        analysis = await self.analyze_command(command)

        thinking_steps = [
            f"1. Received command: '{command}'",
            f"2. Detected intent: {analysis['intent']}",
            f"3. Decision type: {analysis['decision_type'].value}",
            f"4. Confidence level: {analysis['confidence']:.2f}",
            f"5. Extracted entities: {analysis['entities']}",
            f"6. Planned actions: {analysis['required_actions']}",
            f"7. Context aware: {analysis['context_aware']}"
        ]

        return thinking_steps


# Compact test function
async def test_decision_engine():
    """Test the decision engine"""
    from unittest.mock import Mock

    memory = Mock()
    memory.get_user_preferences.return_value = {}
    memory.store_pattern.return_value = True

    engine = DecisionEngine(memory)

    test_commands = [
        "hello jarvis",
        "open chrome browser",
        "play some music",
        "search for artificial intelligence",
        "write a letter about climate change"
    ]

    for command in test_commands:
        print(f"\nTesting: '{command}'")
        analysis = await engine.analyze_command(command)
        response = await engine.formulate_response(command, analysis)

        print(f"Intent: {analysis['intent']}")
        print(f"Response: {response}")
        print(f"Confidence: {analysis['confidence']:.2f}")


if __name__ == "__main__":
    asyncio.run(test_decision_engine())
