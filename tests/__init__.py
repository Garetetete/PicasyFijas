import sys
import os

# Automatically add src to path when tests module is imported
sys.path.insert(0, 
    os.path.abspath(
    os.path.join(
        os.path.dirname(__file__), '../app')))