import json
import sqlite3
import pickle
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from pathlib import Path
import logging


class MemoryManager:
    """
    Compact but powerful memory management system for JARVIS
    Handles short-term, long-term, and episodic memory with efficient storage
    """

    def __init__(self, db_path: str = "memory/jarvis_memory.db"):
        self.db_path = db_path
        self.short_term_memory = {}
        self.memory_cache = {}
        self.max_cache_size = 1000

        # Initialize database and memory systems
        self._init_database()
        self._load_frequent_memory()

        logging.info("Memory Manager initialized")

    def _init_database(self):
        """Initialize SQLite database with optimized schema"""
        Path("memory").mkdir(exist_ok=True)

        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")  # Better performance
        self.cursor = self.conn.cursor()

        # Core memory tables
        tables = {
            "conversations": """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    user_input TEXT,
                    assistant_response TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    intent TEXT,
                    confidence REAL,
                    context_hash TEXT
                )
            """,
            "user_preferences": """
                CREATE TABLE IF NOT EXISTS user_preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    category TEXT,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """,
            "knowledge_base": """
                CREATE TABLE IF NOT EXISTS knowledge_base (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT,
                    information TEXT,
                    source TEXT,
                    confidence REAL,
                    last_accessed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    access_count INTEGER DEFAULT 0
                )
            """,
            "automation_patterns": """
                CREATE TABLE IF NOT EXISTS automation_patterns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pattern_type TEXT,
                    command_template TEXT,
                    success_rate REAL,
                    usage_count INTEGER DEFAULT 0,
                    last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """,
            "episodic_memory": """
                CREATE TABLE IF NOT EXISTS episodic_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT,
                    description TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    importance INTEGER DEFAULT 1,
                    tags TEXT
                )
            """,
            "conversation_summaries": """
                CREATE TABLE IF NOT EXISTS conversation_summaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    summary TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """,
        }

        for table_name, schema in tables.items():
            self.cursor.execute(schema)

        # Enterprise scope columns for tenant-aware memory.
        self._ensure_column("conversations", "tenant_id", "TEXT")
        self._ensure_column("conversations", "workspace_id", "TEXT")
        self._ensure_column("knowledge_base", "tenant_id", "TEXT")
        self._ensure_column("knowledge_base", "workspace_id", "TEXT")
        self._ensure_column("knowledge_base", "metadata_json", "TEXT")
        self._ensure_column("conversation_summaries", "tenant_id", "TEXT")
        self._ensure_column("conversation_summaries", "workspace_id", "TEXT")

        # Create indexes for faster queries
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_conversations_timestamp ON conversations(timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_conversations_intent ON conversations(intent)",
            "CREATE INDEX IF NOT EXISTS idx_knowledge_topic ON knowledge_base(topic)",
            "CREATE INDEX IF NOT EXISTS idx_episodic_importance ON episodic_memory(importance)",
            "CREATE INDEX IF NOT EXISTS idx_summaries_timestamp ON conversation_summaries(timestamp)",
            # Needed for store_pattern() UPSERT ON CONFLICT(...) to work
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_automation_patterns_unique ON automation_patterns(pattern_type, command_template)",
        ]

        for index in indexes:
            self.cursor.execute(index)

        self.conn.commit()

    def _ensure_column(self, table_name: str, column_name: str, column_type: str) -> None:
        self.cursor.execute(f"PRAGMA table_info({table_name})")
        columns = {row[1] for row in self.cursor.fetchall()}
        if column_name not in columns:
            self.cursor.execute(
                f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"
            )

    def _load_frequent_memory(self):
        """Load frequently accessed memory into cache"""
        try:
            # Load recent conversations
            self.cursor.execute(
                "SELECT * FROM conversations ORDER BY timestamp DESC LIMIT 100"
            )
            recent_convos = self.cursor.fetchall()

            # Load user preferences
            self.cursor.execute("SELECT * FROM user_preferences")
            prefs = self.cursor.fetchall()

            for key, value, category, _ in prefs:
                self.memory_cache[f"pref_{key}"] = value

            logging.info(f"Loaded {len(recent_convos)} conversations and {len(prefs)} preferences into cache")

        except Exception as e:
            logging.error(f"Error loading frequent memory: {e}")

    async def store_conversation(
        self,
        user_input: str,
        assistant_response: str,
        intent: str = None,
        confidence: float = 0.0,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> bool:
        """Store conversation with context hashing"""
        try:
            context_hash = self._generate_context_hash(user_input)

            self.cursor.execute('''
                INSERT INTO conversations
                (session_id, user_input, assistant_response, intent, confidence, context_hash, tenant_id, workspace_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                self._get_session_id(),
                user_input,
                assistant_response,
                intent,
                confidence,
                context_hash,
                tenant_id,
                workspace_id,
            ))

            self.conn.commit()

            # Update short-term memory
            self.short_term_memory['last_conversation'] = {
                'input': user_input,
                'response': assistant_response,
                'timestamp': datetime.now()
            }

            return True

        except Exception as e:
            logging.error(f"Error storing conversation: {e}")
            return False

    async def store_knowledge(
        self,
        topic: str,
        information: str,
        source: str = "user",
        confidence: float = 1.0,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Store knowledge with automatic deduplication"""
        try:
            # Check for existing knowledge on same topic
            self.cursor.execute(
                """
                SELECT id FROM knowledge_base
                WHERE topic = ? AND information = ?
                  AND COALESCE(tenant_id, '') = COALESCE(?, '')
                  AND COALESCE(workspace_id, '') = COALESCE(?, '')
                """,
                (topic, information, tenant_id, workspace_id)
            )

            if not self.cursor.fetchone():
                self.cursor.execute('''
                    INSERT INTO knowledge_base (topic, information, source, confidence, tenant_id, workspace_id, metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    topic,
                    information,
                    source,
                    confidence,
                    tenant_id,
                    workspace_id,
                    json.dumps(metadata or {}),
                ))

                self.conn.commit()

                # Cache frequently accessed knowledge
                if topic in self.memory_cache:
                    self.memory_cache[topic] = information

            return True

        except Exception as e:
            logging.error(f"Error storing knowledge: {e}")
            return False

    async def store_pattern(self, pattern_type: str, command_template: str,
                          success_rate: float = 1.0) -> bool:
        """Store automation patterns with usage tracking"""
        try:
            self.cursor.execute('''
                INSERT INTO automation_patterns (pattern_type, command_template, success_rate)
                VALUES (?, ?, ?)
                ON CONFLICT(pattern_type, command_template)
                DO UPDATE SET
                    success_rate = (success_rate * usage_count + ?) / (usage_count + 1),
                    usage_count = usage_count + 1,
                    last_used = CURRENT_TIMESTAMP
            ''', (pattern_type, command_template, success_rate, success_rate))

            self.conn.commit()
            return True

        except Exception as e:
            logging.error(f"Error storing pattern: {e}")
            return False

    async def store_episodic_memory(self, event_type: str, description: str,
                                  importance: int = 1, tags: List[str] = None) -> bool:
        """Store episodic memories with importance weighting"""
        try:
            tags_str = json.dumps(tags or [])

            self.cursor.execute('''
                INSERT INTO episodic_memory (event_type, description, importance, tags)
                VALUES (?, ?, ?, ?)
            ''', (event_type, description, importance, tags_str))

            self.conn.commit()
            return True

        except Exception as e:
            logging.error(f"Error storing episodic memory: {e}")
            return False

    async def store_summary(
        self,
        summary: str,
        session_id: str = None,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> bool:
        """Store a short summary of the latest exchange."""
        try:
            if not summary:
                return False
            session_id = session_id or self._get_session_id()
            self.cursor.execute(
                '''
                INSERT INTO conversation_summaries (session_id, summary, tenant_id, workspace_id)
                VALUES (?, ?, ?, ?)
                ''',
                (session_id, summary, tenant_id, workspace_id),
            )
            self.conn.commit()
            return True
        except Exception as e:
            logging.error(f"Error storing summary: {e}")
            return False

    async def get_recent_summaries(
        self,
        limit: int = 5,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[str]:
        """Retrieve recent conversation summaries."""
        try:
            query = "SELECT summary FROM conversation_summaries WHERE 1=1"
            params: List[Any] = []
            if tenant_id:
                query += " AND tenant_id = ?"
                params.append(tenant_id)
            if workspace_id:
                query += " AND workspace_id = ?"
                params.append(workspace_id)
            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)
            self.cursor.execute(query, params)
            rows = self.cursor.fetchall()
            return [row[0] for row in rows]
        except Exception as e:
            logging.error(f"Error retrieving summaries: {e}")
            return []

    async def get_conversation_history(
        self,
        limit: int = 10,
        intent_filter: str = None,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[Dict]:
        """Retrieve conversation history with filtering"""
        try:
            query = "SELECT * FROM conversations WHERE 1=1"
            params = []

            if intent_filter:
                query += " AND intent = ?"
                params.append(intent_filter)
            if tenant_id:
                query += " AND tenant_id = ?"
                params.append(tenant_id)
            if workspace_id:
                query += " AND workspace_id = ?"
                params.append(workspace_id)

            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)

            self.cursor.execute(query, params)
            rows = self.cursor.fetchall()

            return [{
                'id': row[0],
                'session_id': row[1],
                'user_input': row[2],
                'assistant_response': row[3],
                'timestamp': row[4],
                'intent': row[5],
                'confidence': row[6]
            } for row in rows]

        except Exception as e:
            logging.error(f"Error retrieving conversation history: {e}")
            return []

    async def get_knowledge(
        self,
        topic: str,
        min_confidence: float = 0.5,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[str]:
        """Retrieve knowledge on specific topic"""
        try:
            # Check cache first
            cache_key = f"knowledge_{tenant_id or 'global'}_{workspace_id or 'global'}_{topic}"
            if cache_key in self.memory_cache:
                return self.memory_cache[cache_key]

            self.cursor.execute('''
                SELECT information FROM knowledge_base
                WHERE topic = ? AND confidence >= ?
                  AND COALESCE(tenant_id, '') = COALESCE(?, '')
                  AND COALESCE(workspace_id, '') = COALESCE(?, '')
                ORDER BY access_count DESC, last_accessed DESC
            ''', (topic, min_confidence, tenant_id, workspace_id))

            results = [row[0] for row in self.cursor.fetchall()]

            # Update access count
            self.cursor.execute('''
                UPDATE knowledge_base
                SET access_count = access_count + 1, last_accessed = CURRENT_TIMESTAMP
                WHERE topic = ?
                  AND COALESCE(tenant_id, '') = COALESCE(?, '')
                  AND COALESCE(workspace_id, '') = COALESCE(?, '')
            ''', (topic, tenant_id, workspace_id))
            self.conn.commit()

            # Cache results
            self.memory_cache[cache_key] = results

            return results

        except Exception as e:
            logging.error(f"Error retrieving knowledge: {e}")
            return []

    async def get_user_preferences(self) -> Dict[str, Any]:
        """Retrieve all user preferences"""
        try:
            self.cursor.execute("SELECT key, value, category FROM user_preferences")
            rows = self.cursor.fetchall()

            preferences = {}
            for key, value, category in rows:
                try:
                    preferences[key] = json.loads(value)
                except Exception:
                    preferences[key] = value

            return preferences

        except Exception as e:
            logging.error(f"Error retrieving preferences: {e}")
            return {}

    async def set_user_preference(self, key: str, value: Any, category: str = "general") -> bool:
        """Set user preference with automatic JSON serialization"""
        try:
            value_str = json.dumps(value) if isinstance(value, (dict, list)) else str(value)

            self.cursor.execute('''
                INSERT OR REPLACE INTO user_preferences (key, value, category)
                VALUES (?, ?, ?)
            ''', (key, value_str, category))

            self.conn.commit()

            # Update cache
            self.memory_cache[f"pref_{key}"] = value

            return True

        except Exception as e:
            logging.error(f"Error setting preference: {e}")
            return False

    async def get_patterns(self, pattern_type: str = None,
                          min_success_rate: float = 0.7) -> List[Dict]:
        """Retrieve automation patterns with filtering"""
        try:
            query = "SELECT * FROM automation_patterns WHERE success_rate >= ?"
            params = [min_success_rate]

            if pattern_type:
                query += " AND pattern_type = ?"
                params.append(pattern_type)

            query += " ORDER BY success_rate DESC, usage_count DESC"

            self.cursor.execute(query, params)
            rows = self.cursor.fetchall()

            return [{
                'id': row[0],
                'pattern_type': row[1],
                'command_template': row[2],
                'success_rate': row[3],
                'usage_count': row[4],
                'last_used': row[5]
            } for row in rows]

        except Exception as e:
            logging.error(f"Error retrieving patterns: {e}")
            return []

    async def get_context(
        self,
        lookback_hours: int = 24,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Get recent context for decision making"""
        try:
            context = {
                'recent_conversations': await self.get_conversation_history(
                    limit=5,
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                ),
                'recent_summaries': await self.get_recent_summaries(
                    limit=5,
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                ),
                'user_preferences': await self.get_user_preferences(),
                'short_term_memory': self.short_term_memory,
                'timestamp': datetime.now().isoformat()
            }

            return context

        except Exception as e:
            logging.error(f"Error getting context: {e}")
            return {}

    async def search_memory(
        self,
        query: str,
        max_results: int = 10,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[Dict]:
        """Search across all memory types"""
        try:
            results = []

            # Search conversations
            self.cursor.execute('''
                SELECT 'conversation' as type, user_input, assistant_response, timestamp
                FROM conversations
                WHERE (user_input LIKE ? OR assistant_response LIKE ?)
                  AND COALESCE(tenant_id, '') = COALESCE(?, '')
                  AND COALESCE(workspace_id, '') = COALESCE(?, '')
                ORDER BY timestamp DESC LIMIT ?
            ''', (f'%{query}%', f'%{query}%', tenant_id, workspace_id, max_results))

            results.extend(self.cursor.fetchall())

            # Search knowledge base
            self.cursor.execute('''
                SELECT 'knowledge' as type, topic, information, last_accessed
                FROM knowledge_base
                WHERE (topic LIKE ? OR information LIKE ?)
                  AND COALESCE(tenant_id, '') = COALESCE(?, '')
                  AND COALESCE(workspace_id, '') = COALESCE(?, '')
                ORDER BY access_count DESC LIMIT ?
            ''', (f'%{query}%', f'%{query}%', tenant_id, workspace_id, max_results))

            results.extend(self.cursor.fetchall())

            return [{
                'type': row[0],
                'content': row[1],
                'details': row[2],
                'timestamp': row[3]
            } for row in results]

        except Exception as e:
            logging.error(f"Error searching memory: {e}")
            return []

    async def cleanup_old_memory(self, days_to_keep: int = 30) -> bool:
        """Cleanup old memory entries"""
        try:
            cutoff_date = (datetime.now() - timedelta(days=days_to_keep)).strftime('%Y-%m-%d')

            # Clean old conversations (keep high-confidence ones)
            self.cursor.execute('''
                DELETE FROM conversations
                WHERE timestamp < ? AND confidence < 0.8
            ''', (cutoff_date,))

            # Clean old episodic memories with low importance
            self.cursor.execute('''
                DELETE FROM episodic_memory
                WHERE timestamp < ? AND importance < 3
            ''', (cutoff_date,))

            self.conn.commit()

            # Clear cache
            self.memory_cache.clear()
            self._load_frequent_memory()

            return True

        except Exception as e:
            logging.error(f"Error cleaning up memory: {e}")
            return False

    def _generate_context_hash(self, text: str) -> str:
        """Generate hash for context deduplication"""
        return hashlib.md5(text.encode()).hexdigest()

    def _get_session_id(self) -> str:
        """Generate session ID for conversation grouping"""
        return datetime.now().strftime("%Y%m%d")

    async def load_memory(self) -> bool:
        """Load memory state (for initialization)"""
        try:
            self._load_frequent_memory()
            return True
        except Exception as e:
            logging.error(f"Error loading memory: {e}")
            return False

    def get_memory_stats(self) -> Dict[str, int]:
        """Get memory usage statistics"""
        try:
            stats = {}

            tables = ['conversations', 'user_preferences', 'knowledge_base',
                     'automation_patterns', 'episodic_memory']

            for table in tables:
                self.cursor.execute(f"SELECT COUNT(*) FROM {table}")
                stats[table] = self.cursor.fetchone()[0]

            stats['cache_size'] = len(self.memory_cache)
            stats['short_term_entries'] = len(self.short_term_memory)

            return stats

        except Exception as e:
            logging.error(f"Error getting memory stats: {e}")
            return {}

    def close(self):
        """Close database connection"""
        if hasattr(self, 'conn'):
            self.conn.close()


# Compact test function
async def test_memory_manager():
    """Test the memory manager"""
    memory = MemoryManager(":memory:")  # In-memory database for testing

    # Test conversation storage
    await memory.store_conversation(
        "hello jarvis",
        "Hello! How can I help you?",
        "greeting",
        0.9
    )

    # Test knowledge storage
    await memory.store_knowledge(
        "python",
        "Python is a programming language",
        "system",
        1.0
    )

    # Test preferences
    await memory.set_user_preference("theme", "dark", "ui")
    await memory.set_user_preference("voice_speed", 1.2, "audio")

    # Test retrieval
    history = await memory.get_conversation_history()
    knowledge = await memory.get_knowledge("python")
    prefs = await memory.get_user_preferences()

    print("Conversation History:", len(history))
    print("Python Knowledge:", knowledge)
    print("User Preferences:", prefs)
    print("Memory Stats:", memory.get_memory_stats())

    memory.close()


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_memory_manager())
