# setup_complete.py
import os
import subprocess
import sys
from pathlib import Path


def setup_complete_jarvis():
    print("Setting up complete JARVIS system...")

    folders = [
        "core/brain",
        "core/voice",
        "core/automation",
        "memory",
        "ui/src/pages",
        "ui/src/components",
        "ui/public",
    ]

    for folder in folders:
        Path(folder).mkdir(parents=True, exist_ok=True)
        print(f"Created: {folder}/")

    init_files = [
        "core/__init__.py",
        "core/brain/__init__.py",
        "core/voice/__init__.py",
        "core/automation/__init__.py",
    ]

    for file_path in init_files:
        Path(file_path).touch()
        print(f"Created: {file_path}")

    try:
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "speechrecognition",
                "pyttsx3",
                "python-dotenv",
                "rich",
                "textual",
            ]
        )
        print("Python dependencies installed.")
    except Exception as exc:
        print(f"Python dependencies failed: {exc}")

    ui_path = Path("ui")
    if ui_path.exists():
        try:
            os.chdir("ui")
            subprocess.check_call([sys.executable, "-m", "pip", "install", "virtualenv"])
            print("UI helper dependencies installed.")
            os.chdir("..")
        except Exception as exc:
            print(f"UI dependency setup failed: {exc}")
    else:
        print("UI folder not found, running in backend-only mode.")

    print("\nSetup complete.")
    print("\nTo run JARVIS voice mode:")
    print("  python main.py")
    print("\nTo run JARVIS CODE:")
    print("  python main.py --mode code")
    print("\nBrowser UI:")
    print("  http://localhost:3000")
    return True


if __name__ == "__main__":
    setup_complete_jarvis()
