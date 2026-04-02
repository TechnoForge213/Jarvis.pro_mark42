import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Callable, Any
import schedule
import time
import threading
from pathlib import Path
import sqlite3
import os

class TaskScheduler:
    """
    Advanced task scheduler for JARVIS with persistent memory
    Handles reminders, recurring tasks, and intelligent scheduling
    """
    
    def __init__(self, memory_db_path: str = "memory/schedules.db"):
        self.schedule = schedule
        self.memory_db_path = memory_db_path
        self.scheduled_tasks: Dict[str, Dict] = {}
        self.callbacks: Dict[str, Callable] = {}
        self.is_running = False
        self.scheduler_thread = None
        
        # Initialize database
        self._init_database()
        
        # Load existing schedules from memory
        self._load_schedules_from_memory()
        
        logging.info("Task Scheduler initialized")
    
    def _init_database(self):
        """Initialize SQLite database for persistent schedule storage"""
        Path("memory").mkdir(exist_ok=True)
        
        self.conn = sqlite3.connect(self.memory_db_path, check_same_thread=False)
        self.cursor = self.conn.cursor()
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_name TEXT UNIQUE,
                task_type TEXT,
                schedule_time TEXT,
                recurrence TEXT,
                task_data TEXT,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_executed TIMESTAMP
            )
        ''')
        
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reminder_text TEXT,
                remind_time TEXT,
                is_recurring BOOLEAN DEFAULT FALSE,
                recurrence_pattern TEXT,
                is_completed BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        self.conn.commit()
    
    def _load_schedules_from_memory(self):
        """Load schedules from database into memory"""
        try:
            # Load scheduled tasks
            self.cursor.execute("SELECT * FROM schedules WHERE is_active = TRUE")
            schedules = self.cursor.fetchall()
            
            for schedule_row in schedules:
                task_id, task_name, task_type, schedule_time, recurrence, task_data, is_active, created_at, last_executed = schedule_row
                
                self.scheduled_tasks[task_name] = {
                    'task_type': task_type,
                    'schedule_time': schedule_time,
                    'recurrence': recurrence,
                    'task_data': json.loads(task_data) if task_data else {},
                    'last_executed': last_executed
                }
                
                # Re-schedule the task
                self._schedule_from_memory(task_name, task_type, schedule_time, recurrence)
            
            logging.info(f"Loaded {len(schedules)} schedules from memory")
            
        except Exception as e:
            logging.error(f"Error loading schedules from memory: {e}")
    
    def _schedule_from_memory(self, task_name: str, task_type: str, schedule_time: str, recurrence: str):
        """Re-schedule a task from memory"""
        try:
            if task_type == "daily":
                time_obj = datetime.strptime(schedule_time, "%H:%M").time()
                self.schedule.every().day.at(schedule_time).do(
                    self._execute_task, task_name
                ).tag(task_name)
                
            elif task_type == "weekly":
                day, time_str = schedule_time.split("_")
                getattr(self.schedule.every(), day.lower()).at(time_str).do(
                    self._execute_task, task_name
                ).tag(task_name)
                
            elif task_type == "monthly":
                day, time_str = schedule_time.split("_")
                # Schedule for specific day of month
                self.schedule.every().month.at(time_str).do(
                    self._execute_task, task_name
                ).tag(task_name)
                
            elif task_type == "interval":
                # Handle intervals like "30 minutes", "2 hours"
                amount, unit = recurrence.split()
                interval_method = getattr(self.schedule.every(int(amount)), unit)
                interval_method.do(self._execute_task, task_name).tag(task_name)
                
            logging.info(f"Re-scheduled task from memory: {task_name}")
            
        except Exception as e:
            logging.error(f"Error re-scheduling task {task_name}: {e}")
    
    def add_reminder(self, reminder_text: str, remind_time: str, is_recurring: bool = False, recurrence_pattern: str = None) -> bool:
        """
        Add a new reminder
        
        Args:
            reminder_text: The reminder message
            remind_time: When to remind (format: "YYYY-MM-DD HH:MM" or "HH:MM" for today)
            is_recurring: Whether this is a recurring reminder
            recurrence_pattern: Pattern for recurrence ("daily", "weekly", "monthly")
        
        Returns:
            bool: Success status
        """
        try:
            # Parse remind_time
            if len(remind_time) == 5:  # Format: "HH:MM"
                today = datetime.now().strftime("%Y-%m-%d")
                remind_time = f"{today} {remind_time}"
            
            # Store in database
            self.cursor.execute('''
                INSERT INTO reminders (reminder_text, remind_time, is_recurring, recurrence_pattern)
                VALUES (?, ?, ?, ?)
            ''', (reminder_text, remind_time, is_recurring, recurrence_pattern))
            
            self.conn.commit()
            
            # Schedule the reminder
            remind_datetime = datetime.strptime(remind_time, "%Y-%m-%d %H:%M")
            now = datetime.now()
            
            if remind_datetime > now:
                delay = (remind_datetime - now).total_seconds()
                
                # Schedule one-time reminder
                asyncio.create_task(self._execute_reminder_after_delay(reminder_text, delay))
                
                # If recurring, set up recurring schedule
                if is_recurring and recurrence_pattern:
                    self._setup_recurring_reminder(reminder_text, recurrence_pattern, remind_time)
            
            logging.info(f"Reminder added: {reminder_text} at {remind_time}")
            return True
            
        except Exception as e:
            logging.error(f"Error adding reminder: {e}")
            return False
    
    async def _execute_reminder_after_delay(self, reminder_text: str, delay: float):
        """Execute reminder after specified delay"""
        await asyncio.sleep(delay)
        await self._trigger_reminder(reminder_text)
    
    def _setup_recurring_reminder(self, reminder_text: str, recurrence_pattern: str, base_time: str):
        """Setup recurring reminder based on pattern"""
        try:
            time_str = base_time.split()[1]  # Extract time part
            
            if recurrence_pattern.lower() == "daily":
                self.schedule.every().day.at(time_str).do(
                    asyncio.create_task, self._trigger_reminder(reminder_text)
                ).tag(f"reminder_{reminder_text}")
                
            elif recurrence_pattern.lower() == "weekly":
                # Assuming reminder for same day weekly
                today = datetime.now().strftime("%A").lower()
                getattr(self.schedule.every(), today).at(time_str).do(
                    asyncio.create_task, self._trigger_reminder(reminder_text)
                ).tag(f"reminder_{reminder_text}")
            
            logging.info(f"Recurring reminder setup: {reminder_text} ({recurrence_pattern})")
            
        except Exception as e:
            logging.error(f"Error setting up recurring reminder: {e}")
    
    async def _trigger_reminder(self, reminder_text: str):
        """Trigger a reminder notification"""
        # This would integrate with your notification system
        logging.info(f"🔔 REMINDER: {reminder_text}")
        
        # Mark as completed in database (for one-time reminders)
        self.cursor.execute('''
            UPDATE reminders SET is_completed = TRUE 
            WHERE reminder_text = ? AND is_recurring = FALSE
        ''', (reminder_text,))
        self.conn.commit()
        
        # Call callback if registered
        if "reminder" in self.callbacks:
            await self.callbacks["reminder"](reminder_text)
    
    def create_recurring_task(self, task_name: str, task_type: str, schedule_time: str, task_data: Dict = None) -> bool:
        """
        Create a recurring task
        
        Args:
            task_name: Unique name for the task
            task_type: "daily", "weekly", "monthly", "interval"
            schedule_time: When to run (format depends on type)
            task_data: Additional task data
        
        Returns:
            bool: Success status
        """
        try:
            task_data = task_data or {}
            
            # Store in database
            self.cursor.execute('''
                INSERT OR REPLACE INTO schedules 
                (task_name, task_type, schedule_time, recurrence, task_data, is_active)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (task_name, task_type, schedule_time, "", json.dumps(task_data), True))
            
            self.conn.commit()
            
            # Schedule the task
            if task_type == "daily":
                self.schedule.every().day.at(schedule_time).do(
                    self._execute_task, task_name
                ).tag(task_name)
                
            elif task_type == "weekly":
                day, time_str = schedule_time.split("_")
                getattr(self.schedule.every(), day.lower()).at(time_str).do(
                    self._execute_task, task_name
                ).tag(task_name)
                
            elif task_type == "interval":
                # schedule_time should be like "30 minutes", "2 hours"
                amount, unit = schedule_time.split()
                interval_method = getattr(self.schedule.every(int(amount)), unit)
                interval_method.do(self._execute_task, task_name).tag(task_name)
            
            self.scheduled_tasks[task_name] = {
                'task_type': task_type,
                'schedule_time': schedule_time,
                'recurrence': "",
                'task_data': task_data
            }
            
            logging.info(f"Recurring task created: {task_name} ({task_type} at {schedule_time})")
            return True
            
        except Exception as e:
            logging.error(f"Error creating recurring task: {e}")
            return False
    
    def _execute_task(self, task_name: str):
        """Execute a scheduled task"""
        try:
            task_info = self.scheduled_tasks.get(task_name)
            if not task_info:
                logging.warning(f"Task not found: {task_name}")
                return
            
            # Update last executed time
            current_time = datetime.now().isoformat()
            self.cursor.execute('''
                UPDATE schedules SET last_executed = ? WHERE task_name = ?
            ''', (current_time, task_name))
            self.conn.commit()
            
            logging.info(f"Executing task: {task_name}")
            
            # Call the registered callback for this task
            if task_name in self.callbacks:
                asyncio.create_task(self.callbacks[task_name](task_info['task_data']))
            else:
                logging.warning(f"No callback registered for task: {task_name}")
                
        except Exception as e:
            logging.error(f"Error executing task {task_name}: {e}")
    
    def register_callback(self, task_name: str, callback: Callable):
        """Register a callback function for a task"""
        self.callbacks[task_name] = callback
        logging.info(f"Callback registered for task: {task_name}")
    
    def get_upcoming_reminders(self, hours_ahead: int = 24) -> List[Dict]:
        """Get reminders due in the next specified hours"""
        try:
            now = datetime.now()
            end_time = now + timedelta(hours=hours_ahead)
            
            self.cursor.execute('''
                SELECT reminder_text, remind_time, is_recurring 
                FROM reminders 
                WHERE datetime(remind_time) BETWEEN datetime(?) AND datetime(?)
                AND is_completed = FALSE
                ORDER BY remind_time
            ''', (now.isoformat(), end_time.isoformat()))
            
            reminders = []
            for row in self.cursor.fetchall():
                reminder_text, remind_time, is_recurring = row
                reminders.append({
                    'text': reminder_text,
                    'time': remind_time,
                    'recurring': bool(is_recurring)
                })
            
            return reminders
            
        except Exception as e:
            logging.error(f"Error getting upcoming reminders: {e}")
            return []
    
    def get_scheduled_tasks(self) -> List[Dict]:
        """Get all scheduled tasks"""
        tasks = []
        for job in self.schedule.get_jobs():
            tasks.append({
                'name': job.tags.pop() if job.tags else 'unknown',
                'next_run': job.next_run,
                'interval': str(job.interval) if hasattr(job, 'interval') else 'N/A'
            })
        return tasks
    
    def cancel_task(self, task_name: str) -> bool:
        """Cancel a scheduled task"""
        try:
            # Cancel in schedule library
            self.schedule.clear(task_name)
            
            # Mark as inactive in database
            self.cursor.execute('''
                UPDATE schedules SET is_active = FALSE WHERE task_name = ?
            ''', (task_name,))
            self.conn.commit()
            
            # Remove from memory
            if task_name in self.scheduled_tasks:
                del self.scheduled_tasks[task_name]
            
            logging.info(f"Task cancelled: {task_name}")
            return True
            
        except Exception as e:
            logging.error(f"Error cancelling task {task_name}: {e}")
            return False
    
    def start_scheduler(self):
        """Start the scheduler in a separate thread"""
        if self.is_running:
            logging.warning("Scheduler is already running")
            return
        
        self.is_running = True
        self.scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        self.scheduler_thread.start()
        logging.info("Task scheduler started")
    
    def _scheduler_loop(self):
        """Main scheduler loop (runs in separate thread)"""
        while self.is_running:
            self.schedule.run_pending()
            time.sleep(1)
    
    def stop_scheduler(self):
        """Stop the scheduler"""
        self.is_running = False
        if self.scheduler_thread:
            self.scheduler_thread.join(timeout=5)
        logging.info("Task scheduler stopped")
    
    def cleanup(self):
        """Cleanup resources"""
        self.stop_scheduler()
        if self.conn:
            self.conn.close()

# Example usage and testing
async def example_usage():
    """Example of how to use the scheduler"""
    scheduler = TaskScheduler()
    
    # Register callbacks
    async def morning_routine(data):
        print("🌅 Executing morning routine!")
        # Add your morning tasks here
    
    async def exercise_reminder(data):
        print("💪 Time for exercise!")
    
    scheduler.register_callback("morning_routine", morning_routine)
    scheduler.register_callback("exercise_reminder", exercise_reminder)
    
    # Add tasks
    scheduler.create_recurring_task("morning_routine", "daily", "07:30", {"action": "wake_up"})
    scheduler.add_reminder("Time for your daily exercise!", "18:00", is_recurring=True, recurrence_pattern="daily")
    
    # Start scheduler
    scheduler.start_scheduler()
    
    # Get upcoming reminders
    reminders = scheduler.get_upcoming_reminders()
    print("Upcoming reminders:", reminders)
    
    return scheduler

if __name__ == "__main__":
    # Test the scheduler
    import asyncio
    asyncio.run(example_usage())