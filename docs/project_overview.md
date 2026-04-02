# TrafficSense: Project Overview

## What is this project?
TrafficSense is a computer vision application designed to automatically detect motorcycle riders who aren't wearing helmets. The system runs locally at the "edge"—meaning directly on the camera hardware or a local computer—so we don't have to constantly upload heavy video streams to a central cloud server. It only uploads data when an actual violation happens.

## The Problem
Usually, city traffic enforcement relies heavily on humans staring at camera feeds all day, which leads to mistakes and fatigue. Automating this has historically been tough because older algorithms rely on basic tricks (like checking how dark or bright a rider's head is) rather than actually "seeing" helmets, which leads to a massive number of false alarms.

## How the System Works
1. **Camera Feed**: The system ingests standard video or live CCTV feeds.
2. **Finding the Bikes**: We use YOLOv11 to find all the motorcycles and people in the frame.
3. **Checking for Helmets**: Once we locate a rider, we grab their bounding box and pass it to a secondary YOLOv8 model. We intentionally feed it the upper body (not just the face) because the model performs significantly better when it has physical context.
4. **Smart Tracking**: Instead of flagging someone off of a single bad frame, our ByteTrack system watches a rider across multiple frames. They only get flagged if they consistently fail the helmet check (e.g., 4 out of 5 consecutive frames).
5. **Secure Uploading**: When a violation is confirmed, we snap a picture and generate a unique SHA-256 digital footprint (hash) for it. The text data is instantly fired off to the Cloud via MQTT, while the heavier picture uploads silently in the background. The hash ensures the picture and the database entry match up perfectly.

## Tech Stack
| Component | What we used | Why we used it |
| --- | --- | --- |
| Object Detection | YOLOv11 | Incredibly fast at finding vehicles and people. |
| Helmet Checker | YOLOv8 | Fine-tuned specifically for parsing bare heads vs helmets. |
| Object Tracking | ByteTrack | Allows us to assign IDs to riders so we don't count the same person twice. |
| Data Transfer | HiveMQ (MQTT) | Super lightweight protocol to send alerts instantly. |
| Backend Server | FastAPI | Handles the incoming evidence and serves our dashboard. |
| Databases | SQLite3 | Simple, local relational database mapping out the events. |

## The Results
In our most intensive continuous tests, the system handled over 150 moving evaluations dynamically.
By feeding the model the correct body proportions, it accurately captured 151 "No Helmet" events at an average confidence score of 0.53, while Helmets passed cleanly at 0.73. We completely eliminated the need for fallback brightness-checking algorithms, meaning the system now runs on 100% pure machine learning logic.
