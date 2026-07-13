import os   
import sys
import time
import json

# Ensure app imports work when run directly
CURRENT_DIR = os.path.dirname(__file__)
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, os.path.abspath(os.path.join(CURRENT_DIR, '..')))

from backend.core.suggestions import SearchSuggestions

def main():
    try:
        svc = SearchSuggestions()
        # Force build regardless of current state in this subprocess
        svc.rebuild_index()
        # Emit a simple line so supervisors can parse logs if desired
        print("SSE {\"type\": \"suggestions\", \"message\": \"rebuild_complete\"}")
    except Exception as e:
        print(f"SSE {{\"type\": \"suggestions\", \"message\": \"rebuild_error\", \"error\": \"{str(e)}\"}}")

if __name__ == '__main__':
    main()


