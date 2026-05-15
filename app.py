from flask import Flask, request, jsonify
import json, base64, tempfile, os, sys
sys.path.insert(0, '.')
from build_report import build_report

app = Flask(__name__)

@app.route('/build', methods=['POST'])
def build():
    data = request.json
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
        path = f.name
    build_report(data['viral_data'], data['transcript_data'], data['action_data'], data['config'], path)
    with open(path, 'rb') as f:
        b64 = base64.b64encode(f.read()).decode()
    os.unlink(path)
    return jsonify({"pdf_file_base64": b64})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))