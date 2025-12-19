#!/usr/bin/env python3
"""
NetPet Stance-Based Scanner
Dynamic scanning that adapts to current security stance
Includes behavioral prediction engine integration
"""

import sys
import time
import subprocess
import signal
import sqlite3
from datetime import datetime
from pathlib import Path

# Add NetPet to path
sys.path.insert(0, '/opt/netpet')

from core.stance_engine import StanceEngine

# Prediction engine import (optional - graceful fallback)
try:
    from core.prediction_engine import PredictionEngine
    PREDICTION_AVAILABLE = True
except ImportError:
    PREDICTION_AVAILABLE = False
    print("⚠️  Prediction engine not available")

# Configuration
DEVICE_HOSTNAME = "lepotato"
SCANNER_SCRIPT = "/opt/netpet/scripts/lepotato_scanner.sh"
LOG_FILE = "/opt/netpet/logs/stance_scanner.log"
BLE_LOCK_FILE = Path("/tmp/netpet_ble.lock")

# Global flag for graceful shutdown
running = True


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully"""
    global running
    log(f"Received signal {signum}, shutting down gracefully...")
    running = False


def log(message: str):
    """Log with timestamp"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_msg = f"[{timestamp}] {message}"
    print(log_msg)
    
    try:
        with open(LOG_FILE, 'a') as f:
            f.write(log_msg + '\n')
    except Exception as e:
        print(f"Failed to write to log: {e}")


def check_ble_lock():
    """Check if BLE operations are in progress and wait if needed"""
    if BLE_LOCK_FILE.exists():
        log("⏸️  BLE operation in progress, pausing stance scanner...")

        # Wait for lock to be released (max 5 minutes)
        max_wait = 300  # 5 minutes
        waited = 0

        while BLE_LOCK_FILE.exists() and waited < max_wait:
            time.sleep(5)
            waited += 5

        if BLE_LOCK_FILE.exists():
            log("⚠️  BLE lock timeout, forcing resume")
            # Clean up stale lock
            try:
                BLE_LOCK_FILE.unlink()
            except:
                pass
        else:
            log("▶️  BLE operation complete, resuming stance scanner")

        return True
    return False


def get_recently_seen_devices(minutes: int = 5) -> list:
    """Get devices seen in the last N minutes for prediction recording"""
    try:
        conn = sqlite3.connect("/opt/netpet/db/grimoire.db")
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("""
            SELECT d.id, d.uid, d.signal_strength
            FROM devices d
            WHERE d.last_seen > datetime('now', '-{} minutes')
        """.format(minutes))

        devices = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return devices
    except Exception as e:
        log(f"⚠️  Failed to get recent devices: {e}")
        return []


def record_observation_to_prediction_engine():
    """Record current observation to prediction engine"""
    if not PREDICTION_AVAILABLE:
        return

    try:
        engine = PredictionEngine()
        devices = get_recently_seen_devices(minutes=5)

        if devices:
            result = engine.record_observation(devices)

            if result.get('learning_mode'):
                log(f"📊 Learning: {result['samples']}/{result['samples_required']} samples")
            elif result.get('baseline_ready'):
                log("🎯 Baseline ready! Prediction engine now active")
            else:
                log(f"📊 Recorded {result['recorded']} devices to prediction engine")

    except Exception as e:
        log(f"⚠️  Prediction recording failed: {e}")


def run_scan():
    """Execute scanner script"""
    # Check for BLE lock before scanning
    check_ble_lock()

    try:
        result = subprocess.run(
            [SCANNER_SCRIPT],
            capture_output=True,
            text=True,
            timeout=120  # 2 minute timeout
        )

        if result.returncode != 0:
            log(f"⚠️  Scanner returned error code {result.returncode}")
            if result.stderr:
                log(f"Error: {result.stderr[:200]}")
        else:
            log("✅ Scan completed successfully")
            # Record observation to prediction engine
            record_observation_to_prediction_engine()

        return True

    except subprocess.TimeoutExpired:
        log("❌ Scanner timed out (>2 min)")
        return False

    except Exception as e:
        log(f"❌ Scanner error: {e}")
        return False


def main():
    """Main scan loop with dynamic stance evaluation"""
    global running
    
    # Register signal handlers
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    log("🚀 NetPet Stance Scanner starting...")
    
    engine = StanceEngine(device_hostname=DEVICE_HOSTNAME)
    
    # Initial stance check
    current_stance_info = engine.get_current_stance()
    log(f"📍 Initial stance: {current_stance_info['display_name']} {current_stance_info['emoji']}")
    log(f"   Scan interval: {current_stance_info['scan_interval']}s")
    
    scan_count = 0
    last_stance = current_stance_info['current_stance']
    
    while running:
        try:
            # Re-evaluate stance (if auto mode)
            if current_stance_info.get('auto_mode'):
                new_stance = engine.determine_stance(profile_id=current_stance_info.get('profile_id'))
                
                if new_stance != last_stance:
                    engine._update_stance(new_stance, 'auto_evaluation')
                    current_stance_info = engine.get_current_stance()
                    log(f"🔄 Stance changed: {last_stance} → {new_stance} {current_stance_info['emoji']}")
                    log(f"   New scan interval: {current_stance_info['scan_interval']}s")
                    log(f"   Reason: {current_stance_info.get('trigger_reason', 'auto')}")
                    last_stance = new_stance
            else:
                # Manual override active
                log(f"🔒 Manual override: {current_stance_info['current_stance']}")
            
            # Run scan
            log(f"🔍 Starting scan #{scan_count + 1} (stance: {current_stance_info['display_name']})")
            scan_success = run_scan()
            
            if scan_success:
                scan_count += 1
            
            # Get current stance info (might have changed)
            current_stance_info = engine.get_current_stance()
            scan_interval = current_stance_info['scan_interval']
            
            # Sleep until next scan
            log(f"💤 Sleeping for {scan_interval}s until next scan...")
            
            # Sleep in small chunks to allow graceful shutdown
            sleep_chunks = scan_interval // 10 if scan_interval >= 10 else 1
            chunk_duration = scan_interval / sleep_chunks if sleep_chunks > 0 else scan_interval
            
            for _ in range(int(sleep_chunks)):
                if not running:
                    break
                time.sleep(chunk_duration)
            
        except KeyboardInterrupt:
            log("⚠️  Keyboard interrupt received")
            break
        
        except Exception as e:
            log(f"❌ Error in main loop: {e}")
            import traceback
            log(traceback.format_exc())
            
            # Sleep before retry
            time.sleep(60)
    
    log("👋 NetPet Stance Scanner stopped")
    log(f"📊 Total scans completed: {scan_count}")


if __name__ == "__main__":
    main()

