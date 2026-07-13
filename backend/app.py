import sys
import os
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from flask import Flask, send_from_directory
from flask_cors import CORS
from backend.api.routes import api_blueprint
from backend.config import MONGO_URI, DB_NAME, DOC_COLLECTION
from pymongo import MongoClient, TEXT

app = Flask(__name__, static_folder='../scr')
CORS(app)
client = MongoClient(MONGO_URI)
db = client[DB_NAME]
coll = db[DOC_COLLECTION]


def _ensure_indexes():
    info = coll.index_information()
    if 'docs_text_idx' not in info:
        coll.create_index([
            ('title', TEXT),
            ('content', TEXT),
            ('tokens', TEXT)
        ], name='docs_text_idx', default_language='none')
    if 'tokens_idx' not in info:
        coll.create_index([('tokens', 1)], name='tokens_idx')


_ensure_indexes()
app.register_blueprint(api_blueprint, url_prefix="/api")

@app.route('/favicon.ico')
def favicon():
    return '', 204

@app.route('/')
def serve_index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/assets/<path:filename>')
def serve_assets(filename):
    return send_from_directory('../assets', filename)

@app.route('/<path:path>')
def serve_static_files(path):
    return send_from_directory(app.static_folder, path)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
