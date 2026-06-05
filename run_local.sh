#!/bin/bash
# Healthcare Dashboard — local runner
# Usage: bash run_local.sh [MONGODB_URI]
#   MONGODB_URI defaults to mongodb://localhost:27017

export MONGODB_URI="${1:-mongodb://localhost:27017}"
export PORT="${PORT:-5000}"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "============================================"
echo " Healthcare Dashboard"
echo "============================================"
echo " MongoDB : $MONGODB_URI"
echo " Port    : $PORT"
echo " URL     : http://localhost:$PORT"
echo "============================================"

# Install dependencies if needed
if ! python3 -c "import flask, pymongo, pandas" 2>/dev/null; then
  echo ""
  echo "Installing Python dependencies..."
  pip3 install -r requirements.txt
fi

# Check MongoDB and load data if collections are empty
echo ""
echo "Checking MongoDB connection..."
python3 - <<'PYCHECK'
import os, sys
from pymongo import MongoClient
uri = os.environ.get('MONGODB_URI', 'mongodb://localhost:27017')
try:
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    client.admin.command('ping')
    db = client['healthcare_dashboard']
    h = db.heart_disease.count_documents({})
    s = db.stroke_data.count_documents({})
    if h == 0 or s == 0:
        print(f"Collections empty (heart={h}, stroke={s}). Will load data...")
        sys.exit(1)
    else:
        print(f"Data already loaded: {h} heart records + {s} stroke records. Skipping load.")
        sys.exit(0)
except Exception as e:
    print(f"MongoDB connection FAILED: {e}")
    print("Make sure MongoDB is running: mongod --dbpath <your-data-dir>")
    sys.exit(2)
PYCHECK

STATUS=$?
if [ $STATUS -eq 1 ]; then
    echo "Loading datasets into MongoDB..."
    python3 load_data.py
elif [ $STATUS -eq 2 ]; then
    exit 1
fi

echo ""
echo "Starting Flask server at http://localhost:$PORT ..."
echo "Press Ctrl+C to stop."
echo ""
python3 app.py
