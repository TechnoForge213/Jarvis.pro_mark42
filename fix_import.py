# fix_imports.py
import os
import sys

print("🔧 Fixing Python imports...")

# Add current directory to Python path
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

print(f"📁 Added to path: {current_dir}")
print("✅ Import fix applied!")
print("🎯 Now run: python main.py")