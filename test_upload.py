import requests
import json

url = "http://127.0.0.1:8000/upload-evidence"
data = {"evidence_id": "TEST_EV_ID_123", "edge_id": 9999}
files = {"file": ("test.jpg", b"fake_image_data", "image/jpeg")}

r = requests.post(url, data=data, files=files)
print(r.status_code)
print(r.json())
