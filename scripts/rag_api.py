#!/usr/bin/env python3
"""
Simple RAG API for n8n to query the library_chunks table.
Runs on Potato, called by n8n via HTTP Request node.
"""

from flask import Flask, request, jsonify
import sqlite3
import json
import os

app = Flask(__name__)

DB_PATH = os.environ.get('GRIMOIRE_DB', '/opt/netpet/db/grimoire.db')

@app.route('/search', methods=['POST'])
def search_library():
    """Search library_chunks table for relevant content."""
    try:
        data = request.get_json() or {}
        query = data.get('query', '').strip()
        
        if not query:
            return jsonify({'results': [], 'error': 'No query provided'})
        
        # Build search pattern from first 3 words
        words = query.split()[:3]
        like_pattern = '%' + '%'.join(words) + '%'
        
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Check if table exists
        c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='library_chunks'")
        if not c.fetchone():
            conn.close()
            return jsonify({'results': [], 'error': 'library_chunks table not found'})
        
        c.execute(
            'SELECT content, metadata FROM library_chunks WHERE content LIKE ? LIMIT 5',
            (like_pattern,)
        )
        rows = c.fetchall()
        conn.close()
        
        results = []
        for row in rows:
            results.append({
                'content': row[0],
                'metadata': row[1] if row[1] else '{}'
            })
        
        return jsonify({'results': results, 'query': query})
        
    except Exception as e:
        return jsonify({'results': [], 'error': str(e)})

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({'status': 'ok', 'db_path': DB_PATH})

if __name__ == '__main__':
    # Run on port 5056 (different from telegram bot on 5055)
    app.run(host='0.0.0.0', port=5056, debug=False)

