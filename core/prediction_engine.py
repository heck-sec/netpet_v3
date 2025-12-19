#!/usr/bin/env python3
"""
NetPet Behavioral Prediction Engine
Learns patterns, builds baselines, predicts device presence, detects anomalies
"""

import sqlite3
import json
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from collections import defaultdict

DB_PATH = "/opt/netpet/db/grimoire.db"

# Learning mode requires this many hourly samples before baseline is ready
DEFAULT_MIN_SAMPLES = 168  # 1 week of hourly observations


class PredictionEngine:
    """
    Behavioral prediction engine that:
    1. Records device appearance patterns
    2. Builds baselines per location/time slot
    3. Predicts what SHOULD appear each hour
    4. Compares predictions to reality
    5. Generates anomaly scores
    """

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        import logging
        self.logger = logging.getLogger('prediction_engine')

    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # =========================================================
    #  STATE MANAGEMENT
    # =========================================================
    def get_state(self, key: str, default: str = None) -> Optional[str]:
        """Get NetPet state value"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM netpet_state WHERE key = ?", (key,))
        row = cursor.fetchone()
        conn.close()
        return row['value'] if row else default

    def set_state(self, key: str, value: str):
        """Set NetPet state value"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO netpet_state (key, value, updated_at)
            VALUES (?, ?, ?)
        """, (key, value, datetime.now().isoformat()))
        conn.commit()
        conn.close()

    def get_current_location(self) -> str:
        """Get current location ID"""
        return self.get_state('current_location_id', 'home')

    def get_learning_state(self, location_id: str = None) -> Dict:
        """Get learning state for location"""
        location_id = location_id or self.get_current_location()
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM learning_state WHERE location_id = ?
        """, (location_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return dict(row)
        return {'location_id': location_id, 'mode': 'learning', 'samples_collected': 0}

    def is_learning_mode(self, location_id: str = None) -> bool:
        """Check if location is in learning mode"""
        state = self.get_learning_state(location_id)
        return state.get('mode') == 'learning'

    # =========================================================
    #  PATTERN RECORDING (Called after each scan)
    # =========================================================
    def record_observation(self, devices: List[Dict], location_id: str = None) -> Dict:
        """
        Record device observation from a scan.
        Updates patterns, learning state, and triggers prediction validation.
        
        Args:
            devices: List of device dicts with at least 'id' and optionally 'signal_strength'
            location_id: Location where observation was made
            
        Returns:
            Summary of what was recorded
        """
        location_id = location_id or self.get_current_location()
        now = datetime.now()
        hour = now.hour
        day = now.weekday()  # 0=Monday
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        recorded = 0
        for device in devices:
            device_id = device.get('id')
            if not device_id:
                continue
                
            signal = device.get('signal_strength') or device.get('rssi')
            
            # Update or insert pattern
            cursor.execute("""
                INSERT INTO device_patterns 
                    (device_id, location_id, hour_of_day, day_of_week, 
                     appearance_count, avg_signal, last_seen_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(device_id, location_id, hour_of_day, day_of_week) DO UPDATE SET
                    appearance_count = appearance_count + 1,
                    avg_signal = CASE 
                        WHEN excluded.avg_signal IS NOT NULL 
                        THEN (COALESCE(avg_signal, 0) * appearance_count + excluded.avg_signal) / (appearance_count + 1)
                        ELSE avg_signal
                    END,
                    last_seen_at = excluded.last_seen_at
            """, (device_id, location_id, hour, day, signal, now.isoformat()))
            recorded += 1
        
        # Update learning state
        cursor.execute("""
            UPDATE learning_state 
            SET samples_collected = samples_collected + 1,
                last_sample_at = ?
            WHERE location_id = ?
        """, (now.isoformat(), location_id))
        
        if cursor.rowcount == 0:
            cursor.execute("""
                INSERT INTO learning_state (location_id, samples_collected, last_sample_at)
                VALUES (?, 1, ?)
            """, (location_id, now.isoformat()))
        
        conn.commit()
        
        # Check if learning complete
        learning = self.get_learning_state(location_id)
        samples = learning.get('samples_collected', 0)
        min_required = learning.get('min_samples_required', DEFAULT_MIN_SAMPLES)
        
        result = {
            'recorded': recorded,
            'location': location_id,
            'hour': hour,
            'day': day,
            'learning_mode': learning.get('mode') == 'learning',
            'samples': samples,
            'samples_required': min_required
        }
        
        # Auto-transition from learning to active
        if learning.get('mode') == 'learning' and samples >= min_required:
            self._build_baseline(location_id)
            cursor.execute("""
                UPDATE learning_state 
                SET mode = 'active', baseline_ready_at = ?
                WHERE location_id = ?
            """, (now.isoformat(), location_id))
            conn.commit()
            result['baseline_ready'] = True
            result['learning_mode'] = False
        
        conn.close()
        return result

    # =========================================================
    #  BASELINE BUILDING
    # =========================================================
    def _build_baseline(self, location_id: str):
        """Build baseline from collected patterns"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Get all unique hour/day combinations with their devices
        cursor.execute("""
            SELECT hour_of_day, day_of_week,
                   GROUP_CONCAT(device_id) as device_ids,
                   COUNT(DISTINCT device_id) as device_count,
                   SUM(appearance_count) as total_appearances
            FROM device_patterns
            WHERE location_id = ?
            GROUP BY hour_of_day, day_of_week
        """, (location_id,))

        rows = cursor.fetchall()

        for row in rows:
            hour = row['hour_of_day']
            day = row['day_of_week']
            device_ids = row['device_ids'].split(',') if row['device_ids'] else []
            count = row['device_count']

            cursor.execute("""
                INSERT OR REPLACE INTO location_baselines
                    (location_id, hour_of_day, day_of_week,
                     expected_device_count, expected_devices, sample_count)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (location_id, hour, day, count, json.dumps(device_ids), row['total_appearances']))

        conn.commit()
        conn.close()

    def get_baseline(self, location_id: str = None, hour: int = None, day: int = None) -> Dict:
        """Get baseline for specific time slot"""
        location_id = location_id or self.get_current_location()
        now = datetime.now()
        hour = hour if hour is not None else now.hour
        day = day if day is not None else now.weekday()

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM location_baselines
            WHERE location_id = ? AND hour_of_day = ? AND day_of_week = ?
        """, (location_id, hour, day))
        row = cursor.fetchone()
        conn.close()

        if row:
            result = dict(row)
            result['expected_devices'] = json.loads(result['expected_devices']) if result['expected_devices'] else []
            return result
        return None

    # =========================================================
    #  PREDICTION & VALIDATION
    # =========================================================
    def make_prediction(self, location_id: str = None) -> Dict:
        """Generate prediction for current hour"""
        location_id = location_id or self.get_current_location()
        now = datetime.now()
        hour = now.hour
        day = now.weekday()

        # Check if still learning
        if self.is_learning_mode(location_id):
            state = self.get_learning_state(location_id)
            return {
                'status': 'learning',
                'samples': state.get('samples_collected', 0),
                'required': state.get('min_samples_required', DEFAULT_MIN_SAMPLES),
                'message': f"Still learning... {state.get('samples_collected', 0)}/{DEFAULT_MIN_SAMPLES} samples"
            }

        baseline = self.get_baseline(location_id, hour, day)

        if not baseline:
            return {
                'status': 'no_baseline',
                'message': f"No baseline for {location_id} at hour {hour}, day {day}"
            }

        conn = self.get_connection()
        cursor = conn.cursor()

        # Store prediction
        cursor.execute("""
            INSERT INTO predictions
                (location_id, hour_of_day, day_of_week,
                 predicted_devices, predicted_count)
            VALUES (?, ?, ?, ?, ?)
        """, (location_id, hour, day,
              json.dumps(baseline['expected_devices']),
              baseline['expected_device_count']))

        prediction_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # Update state
        self.set_state('last_prediction_hour', str(hour))

        return {
            'status': 'predicted',
            'prediction_id': prediction_id,
            'location': location_id,
            'hour': hour,
            'day': day,
            'expected_devices': baseline['expected_devices'],
            'expected_count': baseline['expected_device_count'],
            'variance_threshold': baseline['variance_threshold']
        }

    def validate_prediction(self, prediction_id: int, actual_devices: List[int]) -> Dict:
        """
        Compare prediction to actual devices seen.
        Calculate anomaly score and log anomalies.
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        # Get prediction
        cursor.execute("SELECT * FROM predictions WHERE id = ?", (prediction_id,))
        pred = cursor.fetchone()

        if not pred:
            conn.close()
            return {'error': 'Prediction not found'}

        predicted = set(json.loads(pred['predicted_devices']) if pred['predicted_devices'] else [])
        actual = set(str(d) for d in actual_devices)  # Ensure string comparison

        # Convert predicted to strings for comparison
        predicted_str = set(str(p) for p in predicted)

        missing = predicted_str - actual  # Expected but not seen
        unexpected = actual - predicted_str  # Seen but not expected

        # Calculate anomaly score (0-100)
        anomaly_score = self._calculate_anomaly_score(
            predicted_count=len(predicted),
            actual_count=len(actual),
            missing_count=len(missing),
            unexpected_count=len(unexpected),
            variance_threshold=0.3  # 30% default
        )

        # Update prediction record
        cursor.execute("""
            UPDATE predictions SET
                actual_devices = ?,
                actual_count = ?,
                missing_devices = ?,
                unexpected_devices = ?,
                anomaly_score = ?,
                validated_at = ?
            WHERE id = ?
        """, (
            json.dumps(list(actual)),
            len(actual),
            json.dumps(list(missing)),
            json.dumps(list(unexpected)),
            anomaly_score,
            datetime.now().isoformat(),
            prediction_id
        ))

        # Log anomalies
        if anomaly_score > 30:
            self._log_anomaly(
                cursor=cursor,
                location_id=pred['location_id'],
                prediction_id=prediction_id,
                anomaly_type='deviation',
                score=anomaly_score,
                description=f"Anomaly detected: {len(missing)} missing, {len(unexpected)} unexpected",
                context={
                    'missing': list(missing),
                    'unexpected': list(unexpected),
                    'predicted': list(predicted_str),
                    'actual': list(actual)
                }
            )

        conn.commit()
        conn.close()

        return {
            'prediction_id': prediction_id,
            'predicted_count': len(predicted),
            'actual_count': len(actual),
            'missing': list(missing),
            'unexpected': list(unexpected),
            'anomaly_score': anomaly_score,
            'severity': self._score_to_severity(anomaly_score)
        }

    def _calculate_anomaly_score(self, predicted_count: int, actual_count: int,
                                  missing_count: int, unexpected_count: int,
                                  variance_threshold: float = 0.3) -> float:
        """
        Calculate anomaly score 0-100.
        Higher = more anomalous.
        """
        if predicted_count == 0:
            # No baseline yet - unexpected devices are more concerning
            return min(100, unexpected_count * 20)

        # Base score from count difference
        count_diff = abs(predicted_count - actual_count)
        count_ratio = count_diff / max(predicted_count, 1)

        # Weighted factors
        missing_weight = 15  # Each missing device adds 15 points
        unexpected_weight = 25  # Each unexpected device adds 25 points (more concerning)
        count_weight = 20  # Count difference contributes up to 20 points

        score = (
            missing_count * missing_weight +
            unexpected_count * unexpected_weight +
            min(count_ratio * 100, count_weight)
        )

        return min(100, score)

    def _score_to_severity(self, score: float) -> str:
        """Convert anomaly score to severity level"""
        if score >= 70:
            return 'critical'
        elif score >= 50:
            return 'high'
        elif score >= 30:
            return 'medium'
        elif score >= 10:
            return 'low'
        return 'info'

    def _log_anomaly(self, cursor, location_id: str, prediction_id: int,
                     anomaly_type: str, score: float, description: str,
                     context: Dict, device_id: int = None):
        """Log anomaly to anomaly_log table"""
        severity = self._score_to_severity(score)
        cursor.execute("""
            INSERT INTO anomaly_log
                (location_id, device_id, prediction_id, anomaly_type,
                 severity, score, description, context)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (location_id, device_id, prediction_id, anomaly_type,
              severity, score, description, json.dumps(context)))

    # =========================================================
    #  STATUS & REPORTING
    # =========================================================
    def get_status(self) -> Dict:
        """Get overall prediction engine status"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Get learning states
        cursor.execute("SELECT * FROM learning_state")
        learning_states = [dict(row) for row in cursor.fetchall()]

        # Get recent predictions
        cursor.execute("""
            SELECT COUNT(*) as total,
                   AVG(anomaly_score) as avg_score,
                   MAX(anomaly_score) as max_score
            FROM predictions
            WHERE predicted_at > datetime('now', '-24 hours')
        """)
        pred_stats = dict(cursor.fetchone())

        # Get recent anomalies
        cursor.execute("""
            SELECT COUNT(*) as count, severity
            FROM anomaly_log
            WHERE detected_at > datetime('now', '-24 hours')
            GROUP BY severity
        """)
        anomaly_counts = {row['severity']: row['count'] for row in cursor.fetchall()}

        # Get device pattern count
        cursor.execute("SELECT COUNT(DISTINCT device_id) FROM device_patterns")
        devices_tracked = cursor.fetchone()[0]

        conn.close()

        return {
            'current_location': self.get_current_location(),
            'learning_states': learning_states,
            'predictions_24h': pred_stats.get('total', 0),
            'avg_anomaly_score_24h': round(pred_stats.get('avg_score') or 0, 1),
            'max_anomaly_score_24h': round(pred_stats.get('max_score') or 0, 1),
            'anomalies_24h': anomaly_counts,
            'devices_tracked': devices_tracked
        }

    def get_recent_anomalies(self, limit: int = 10) -> List[Dict]:
        """Get recent anomalies"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT a.*, d.uid, dd.custom_name
            FROM anomaly_log a
            LEFT JOIN devices d ON a.device_id = d.id
            LEFT JOIN device_details dd ON a.device_id = dd.device_id
            ORDER BY a.detected_at DESC
            LIMIT ?
        """, (limit,))
        anomalies = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return anomalies

    def get_device_pattern(self, device_id: int) -> Dict:
        """Get pattern summary for a device"""
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT hour_of_day, day_of_week, appearance_count, avg_signal
            FROM device_patterns
            WHERE device_id = ?
            ORDER BY appearance_count DESC
        """, (device_id,))

        patterns = [dict(row) for row in cursor.fetchall()]
        conn.close()

        if not patterns:
            return {'device_id': device_id, 'patterns': [], 'summary': 'No patterns recorded'}

        # Find peak times
        total = sum(p['appearance_count'] for p in patterns)
        peak = patterns[0] if patterns else None

        days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

        return {
            'device_id': device_id,
            'total_observations': total,
            'peak_time': f"{days[peak['day_of_week']]} {peak['hour_of_day']}:00" if peak else None,
            'patterns': patterns[:10]  # Top 10 time slots
        }

    def force_baseline_rebuild(self, location_id: str = None):
        """Force rebuild baseline for location"""
        location_id = location_id or self.get_current_location()
        self._build_baseline(location_id)

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE learning_state
            SET mode = 'active', baseline_ready_at = ?
            WHERE location_id = ?
        """, (datetime.now().isoformat(), location_id))
        conn.commit()
        conn.close()

        return {'status': 'rebuilt', 'location': location_id}


    def mark_device_classified(self, device_id: int, device_type: str,
                               ownership: Optional[str], source: str):
        """
        Called when a human classifies a device.
        Updates prediction patterns to expect this device.

        When a user classifies a device as "personal", it becomes expected.
        When classified as "enemy" or blocked, it becomes an anomaly trigger.
        """
        location_id = self.get_current_location()
        now = datetime.now()
        hour = now.hour
        day = now.weekday()

        conn = sqlite3.connect(self.db_path, timeout=30.0)
        cursor = conn.cursor()

        # Boost this device's pattern for current time slot
        # Human classification = strong signal this device is expected here
        cursor.execute("""
            INSERT INTO device_patterns
            (device_id, location_id, hour_of_day, day_of_week, appearance_count, last_seen_at, first_seen_at)
            VALUES (?, ?, ?, ?, 5, ?, ?)
            ON CONFLICT(device_id, location_id, hour_of_day, day_of_week) DO UPDATE SET
                appearance_count = appearance_count + 5,
                last_seen_at = excluded.last_seen_at
        """, (device_id, location_id, hour, day, now.isoformat(), now.isoformat()))

        # If personal/work ownership, mark as expected in current baseline
        if ownership in ('personal', 'work'):
            # Get expected_devices from current baseline, add this device
            cursor.execute("""
                SELECT expected_devices FROM location_baselines
                WHERE location_id = ? AND hour_of_day = ? AND day_of_week = ?
            """, (location_id, hour, day))
            row = cursor.fetchone()

            if row:
                expected = json.loads(row[0] or '[]')
                if device_id not in expected:
                    expected.append(device_id)
                    cursor.execute("""
                        UPDATE location_baselines
                        SET expected_devices = ?, expected_device_count = ?
                        WHERE location_id = ? AND hour_of_day = ? AND day_of_week = ?
                    """, (json.dumps(expected), len(expected), location_id, hour, day))

        # Log this classification event
        cursor.execute("""
            INSERT INTO anomaly_log
            (detected_at, device_id, location_id, anomaly_type, severity, score, description, context)
            VALUES (?, ?, ?, 'classification', 'info', 0, ?, ?)
        """, (
            now.isoformat(), device_id, location_id,
            f"Device classified as {device_type} ({ownership or 'unowned'}) by {source}",
            json.dumps({'device_type': device_type, 'ownership': ownership, 'source': source})
        ))

        conn.commit()
        conn.close()

        self.logger.info(f"Prediction engine updated for classified device {device_id}")


# =========================================================
#  CLI TESTING
# =========================================================
if __name__ == "__main__":
    import sys

    engine = PredictionEngine()

    if len(sys.argv) < 2:
        print("Usage: python prediction_engine.py <command>")
        print("Commands: status, predict, anomalies")
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == 'status':
        import pprint
        pprint.pprint(engine.get_status())
    elif cmd == 'predict':
        import pprint
        pprint.pprint(engine.make_prediction())
    elif cmd == 'anomalies':
        anomalies = engine.get_recent_anomalies()
        for a in anomalies:
            print(f"[{a['severity']}] {a['description']} @ {a['detected_at']}")
    else:
        print(f"Unknown command: {cmd}")

