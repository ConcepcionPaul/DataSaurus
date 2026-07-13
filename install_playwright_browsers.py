#!/usr/bin/env python3
"""
Simple script to install Playwright browsers
"""

import subprocess
import sys

def main():
    print("🦕 Installing Playwright browsers...")
    
    try:
        # Try to install all browsers
        result = subprocess.run([
            sys.executable, "-m", "playwright", "install", "--with-deps"
        ], check=True, capture_output=True, text=True)
        
        print("✅ Playwright browsers installed successfully!")
        print(result.stdout)
        
    except subprocess.CalledProcessError as e:
        print(f"❌ Installation failed: {e}")
        print(f"Error: {e.stderr}")
        
        # Try alternative installation
        print("\n🔄 Trying alternative installation...")
        try:
            subprocess.run([
                sys.executable, "-m", "playwright", "install", "chromium"
            ], check=True)
            print("✅ Chromium installed successfully!")
        except subprocess.CalledProcessError as e2:
            print(f"❌ Alternative installation also failed: {e2}")
            print("\n💡 Manual installation steps:")
            print("1. Run: python -m playwright install")
            print("2. If that fails, try: python -m playwright install chromium")
            print("3. On Windows, you might need to run as administrator")

if __name__ == "__main__":
    main()
