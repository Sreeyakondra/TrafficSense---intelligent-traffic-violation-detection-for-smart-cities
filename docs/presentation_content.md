# Presentation & Poster Material

Here are the extracted talking points for your Final Year Project presentations.

---

### **Abstract**
* TrafficSense is an automated surveillance system that runs Deep Learning models entirely at the "edge" to catch traffic violations without manual intervention.
* It leverages YOLOv11 and YOLOv8 to localize and classify riders locally, eliminating the massive bandwidth costs of streaming raw video to a server.
* Our system strictly uses ML logic (abandoning outdated heuristic fallbacks) and securely links evidence snapshots using SHA-256 cryptographic hashing to ensure data integrity between the street and the cloud database.

### **Problem Statement**
* **Network Strain**: Cities struggle to transmit 24/7 video feeds from thousands of HD cameras to centralized servers.
* **Bad Edge Algorithms**: Traditional edge networks strip away too much context, causing light/brightness-based algorithms to flag massive amounts of false positives on bare heads.
* **Corrupt Data Linking**: API failures commonly result in database rows that have no associated photographic evidence attached to them (`NULL` links).

### **Methodology & Flow**
1. **Capture**: Grabs the frame via RTSP or local video.
2. **Detect**: YOLO isolates specifically motorcycles and intersecting people.
3. **Classify**: Entire upper torso coordinates are pushed to the helmet classifier logic.
4. **Track**: ByteTrack logs the rider over time, requiring 4 consistent failure frames.
5. **Sync**: Instantly packages the violation metadata + unique SHA-256 image hash into an MQTT payload, securely pairing it in the Cloud database.

### **Results (Metrics)**
* **Heuristics reliance**: Dropped to 0%. Fully ML-driven.
* **Helmet Detection Confidence Average:** ~0.73
* **No-Helmet Detection Confidence Average:** ~0.53
* **Hash Integrity**: 100% cloud matching rate resolving evidence link failures.
