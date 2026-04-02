# quick_start.py
import subprocess
import sys
from pathlib import Path


def quick_setup():
    print("Quick JARVIS setup...")

    current_dir = Path(".").resolve()
    print(f"Current directory: {current_dir}")

    if not Path("main.py").exists():
        print("main.py not found. Make sure you are in the project root.")
        print("Expected files: main.py, .env, core/, ui/")
        return False

    if not Path(".env").exists():
        print(".env file not found. Create it with your API keys first.")
        return False

    print("Found main.py and .env.")

    memory_dirs = ["databases", "conversations", "knowledge", "audio/recordings", "logs"]
    for directory in memory_dirs:
        path = Path(f"memory/{directory}")
        path.mkdir(parents=True, exist_ok=True)
        print(f"Created: memory/{directory}/")

    print("Installing Python dependencies...")
    try:
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "speechrecognition",
                "pyttsx3",
                "groq",
                "python-dotenv",
                "requests",
                "rich",
                "textual",
            ]
        )
        print("Core dependencies installed.")
    except Exception as exc:
        print(f"Dependency install failed: {exc}")
        print("Try: pip install speechrecognition pyttsx3 groq python-dotenv requests rich textual")
        return False

    print("\nSetup complete.")
    print("\nNext steps:")
    print("  1. Make sure GROQ_API_KEY or OPENAI_API_KEY is in .env")
    print("  2. Run voice mode: python main.py")
    print("  3. Run coding mode: python main.py --mode code")
    print("  4. If you want the browser UI, run: cd ui && npm run dev")
    print("  5. Open http://localhost:3000 in your browser")
    return True


if __name__ == "__main__":
    quick_setup()
