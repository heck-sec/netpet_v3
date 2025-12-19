#!/usr/bin/env python3
"""NetPet → Meshtastic TCP Bridge"""
import socket
import json
import paho.mqtt.client as mqtt
from time import sleep

MESH_HOST = '192.168.1.82'
MESH_PORT = 4403
MQTT_HOST = 'localhost'
MQTT_PORT = 1883

def send_to_mesh(message):
    """Send text to Meshtastic via TCP"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        sock.connect((MESH_HOST, MESH_PORT))
        
        # Meshtastic expects protobuf, but we'll try simple text first
        sock.send(message.encode('utf-8')[:237])
        sock.close()
        print(f"📡 Sent to mesh: {message}")
        return True
    except Exception as e:
        print(f"❌ Mesh send failed: {e}")
        return False

def on_message(client, userdata, msg):
    """Handle MQTT messages"""
    try:
        topic = msg.topic
        data = json.loads(msg.payload)
        
        if 'diagnostics' in topic and data.get('severity') == 'critical':
            issues = data.get('issues', [])
            mesh_msg = f"NetPet CRITICAL\n" + "\n".join(issues[:2])
            send_to_mesh(mesh_msg)
        
        elif 'alert/critical' in topic:
            alert = data.get('message', 'Alert!')
            send_to_mesh(f"NetPet: {alert}")
            
    except Exception as e:
        print(f"Error: {e}")

# Connect to MQTT
mqtt_client = mqtt.Client()
mqtt_client.on_message = on_message
mqtt_client.connect(MQTT_HOST, MQTT_PORT)
mqtt_client.subscribe("netpet/#")

print("🎧 Listening for NetPet events...")
print(f"📡 Will forward to Meshtastic at {MESH_HOST}:{MESH_PORT}")

mqtt_client.loop_forever()
