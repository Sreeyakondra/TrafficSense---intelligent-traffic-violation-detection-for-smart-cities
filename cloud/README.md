# TrafficSense Cloud Service

## Overview
This is a standalone MQTT subscriber service designed to act as the cloud-side ingestion layer for the TrafficSense system. It receives traffic violation events from edge devices, validates them, and stores them in a persistent database.

## Architecture
The service is fully decoupled from the edge codebase and follows a simple ingestion pattern:
1. **MQTT Subscriber**: Listens for messages on `traffic/violations`.
2. **Validator**: Ensures incoming JSON messages contain all required fields.
3. **Database Handler**: Stores valid violations in a cloud-side SQLite database with an additional ingestion timestamp (`received_at`).

## Project Structure
```
cloud/
├── mqtt_subscriber.py    # Main entry point, handles MQTT logic
├── cloud_db.py           # Database handler for SQLite
├── config.py             # Configuration (Broker, Port, Paths)
├── data/                 # SQLite database storage
│   └── cloud_violations.db
├── logs/                 # Service logs
│   └── cloud.log
└── README.md             # This file
```

## Setup and Development

### Prerequisites
- Python 3.x
- `paho-mqtt` library (compatible with version 2.0+)

### Running the Service
To start the cloud subscriber service:
```bash
python3 -m cloud.mqtt_subscriber
```

### Database Schema
The `cloud_violations` table includes:
- `id`: Internal cloud primary key (auto-increment).
- `edge_id`: The violation ID sent by the edge device.
- `timestamp`: Original violation timestamp from edge.
- `violation_type`: Type of violation (e.g., No Helmet).
- `vehicle_type`: Detected vehicle type.
- `rider_helmet`: Helmet status for rider.
- `pillion_helmet`: Helmet status for pillion.
- `snapshot_path`: Local path to the violation snapshot on the edge device.
- `received_at`: Timestamp when the cloud service received the message.

## Verification
A verification script is provided to test the ingestion flow:
```bash
python3 -m cloud.verify_cloud
```
This script publishes sample valid and invalid messages and checks if they are correctly processed into the database.

## Cloud API

The TrafficSense Cloud service includes a REST API built with FastAPI to expose the stored traffic violation data.

### Prerequisites for API
- `fastapi`
- `uvicorn`
- `pydantic`

You can install these dependencies using `pip`:
```bash
pip install fastapi uvicorn pydantic
```

### Running the API
To run the API server using Uvicorn:
```bash
uvicorn cloud.api:app --reload
```
By default, the API will be available at `http://127.0.0.1:8000`.

### Available Endpoints
- `GET /violations`: Returns a paginated list of all violations, sorted by newest first.
- `GET /violations/{violation_id}`: Returns details of a specific violation by its cloud ID.
- `GET /stats/summary`: Returns a summary of violation statistics.

### Interactive Documentation
Once the API is running, you can access the interactive Swagger UI documentation at:
http://127.0.0.1:8000/docs
