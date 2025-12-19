#!/usr/bin/env python3
"""
Target Profiles - Device category signatures for hunt mode

Each profile defines characteristics that help identify a device type
when hunting for specific categories (drones, phones, trackers, etc.)

US frequencies used by default (315 MHz for automotive, not 433.92 EU)
"""

# Target category profiles with signatures
TARGET_PROFILES = {
    'drone': {
        'display': '🛸 Drone',
        'signals': {
            'wifi': {
                'ssid_patterns': ['DJI*', 'Mavic*', 'Phantom*', 'TELLO*', 'Skydio*', 'Parrot*', 'Autel*', 'FPV*'],
                'oui_prefixes': ['60:60:1F', '34:D2:62', 'B8:3D:A3'],  # DJI, Skydio, Parrot
                'port_signatures': [],
                'weight': 0.4
            },
            'rf': {
                'frequencies': [2400, 2483, 5725, 5850],  # 2.4GHz, 5.8GHz bands
                'modulation': ['FPV', 'FHSS'],
                'weight': 0.3
            },
            'ble': {
                'name_patterns': ['DJI*', 'Mavic*', 'RC-*', 'Autel*'],
                'service_uuids': [],
                'weight': 0.2
            },
            'behavior': {
                'patterns': ['appears_disappears_quickly', 'high_rssi_variance'],
                'weight': 0.1
            }
        },
        'jam_methods': ['wifi_deauth', 'rf_jam_2400', 'rf_jam_5800'],
        'track_interval': 2,
        'notes': 'Most consumer drones use 2.4/5.8GHz WiFi or proprietary protocols'
    },
    
    'phone': {
        'display': '📱 Phone',
        'signals': {
            'wifi': {
                'ssid_patterns': ['*Phone*', '*iPhone*', '*Android*', '*Galaxy*', '*Pixel*'],
                'oui_prefixes': [],  # Too many vendors, use vendor name
                'vendor_keywords': ['apple', 'samsung', 'google', 'oneplus', 'xiaomi', 'huawei', 'oppo'],
                'weight': 0.3
            },
            'ble': {
                'name_patterns': ['iPhone*', '*Phone*', 'Galaxy*', 'Pixel*'],
                'service_uuids': ['FE2C'],  # Apple Nearby
                'adv_types': ['random_address'],  # MAC randomization common
                'weight': 0.4
            },
            'behavior': {
                'patterns': ['mac_randomization', 'probe_requests', 'continuous_presence'],
                'weight': 0.3
            }
        },
        'jam_methods': ['wifi_deauth', 'ble_flood'],
        'track_interval': 5,
        'notes': 'Modern phones randomize MACs - look for probe request patterns'
    },
    
    'tracker': {
        'display': '📍 Tracker',
        'signals': {
            'ble': {
                'name_patterns': ['AirTag*', 'Find My*', 'Tile*', 'SmartTag*', 'Chipolo*'],
                'service_uuids': ['FE2C', 'FEED'],  # Apple, Tile
                'manufacturer_data': ['004C'],  # Apple company ID
                'weight': 0.6
            },
            'rf': {
                'frequencies': [315, 433.92],  # Some trackers use Sub-GHz
                'weight': 0.2
            },
            'behavior': {
                'patterns': ['periodic_beacon', 'low_power', 'stationary'],
                'weight': 0.2
            }
        },
        'jam_methods': ['ble_flood'],
        'track_interval': 10,
        'notes': 'AirTags rotate address every 15min. Look for Apple manufacturer data.'
    },
    
    'camera': {
        'display': '📷 Camera',
        'signals': {
            'wifi': {
                'ssid_patterns': ['*Cam*', '*Ring*', '*Wyze*', '*Nest*', '*Blink*', '*Arlo*', 'IPCAM*'],
                'oui_prefixes': [],
                'vendor_keywords': ['wyze', 'ring', 'nest', 'arlo', 'hikvision', 'dahua', 'reolink'],
                'port_signatures': [80, 443, 554, 8080, 8554],  # HTTP, HTTPS, RTSP
                'weight': 0.4
            },
            'behavior': {
                'patterns': ['continuous_stream', 'high_bandwidth', 'cloud_connection'],
                'weight': 0.3
            },
            'infrared': {
                'patterns': ['ir_led_visible'],  # Night vision LEDs
                'weight': 0.3
            }
        },
        'jam_methods': ['wifi_deauth', 'wifi_jam'],
        'track_interval': 5,
        'notes': 'Look for RTSP ports (554, 8554) and streaming protocols'
    },
    
    'car': {
        'display': '🚗 Vehicle',
        'signals': {
            'rf': {
                'frequencies': [315, 433.92, 868],  # Key fobs, TPMS
                'modulation': ['ASK', 'FSK'],
                'weight': 0.5
            },
            'ble': {
                'name_patterns': ['Tesla*', '*Car*', 'BMW*', 'Audi*'],
                'weight': 0.2
            },
            'wifi': {
                'ssid_patterns': ['Tesla*', '*CarPlay*', 'WiFi-Car*'],
                'weight': 0.2
            },
            'gps': {
                'patterns': ['moving_target'],
                'weight': 0.1
            }
        },
        'jam_methods': ['rf_jam_315', 'rf_jam_433', 'wifi_deauth'],
        'track_interval': 3,
        'notes': 'US uses 315MHz for TPMS/keyfobs, EU uses 433.92MHz'
    },
    
    'keyfob': {
        'display': '🔑 Key Fob',
        'signals': {
            'rf': {
                'frequencies': [315, 433.92],  # 315 US, 433.92 EU
                'modulation': ['ASK', 'OOK'],
                'burst_pattern': 'short_repeated',
                'weight': 0.8
            },
            'behavior': {
                'patterns': ['burst_on_button', 'rolling_code'],
                'weight': 0.2
            }
        },
        'jam_methods': ['rf_jam_315', 'rf_jam_433', 'replay'],
        'track_interval': 1,
        'notes': 'Most US keyfobs at 315MHz. Capture with Flipper or HackRF.'
    },
    
    'iot': {
        'display': '🏠 Smart Home',
        'signals': {
            'wifi': {
                'ssid_patterns': ['*Smart*', '*IoT*', '*ESP*', '*Tuya*'],
                'vendor_keywords': ['espressif', 'tuya', 'sonoff', 'shelly', 'tasmota'],
                'port_signatures': [80, 8080, 8123],
                'weight': 0.4
            },
            'zigbee': {
                'weight': 0.3
            },
            'zwave': {
                'weight': 0.2
            },
            'ble': {
                'name_patterns': ['*Smart*', '*Bulb*', '*Plug*', '*Switch*'],
                'weight': 0.1
            }
        },
        'jam_methods': ['wifi_deauth', 'zigbee_jam', 'zwave_jam'],
        'track_interval': 10,
        'notes': 'ESP-based devices common. Check for Tuya/SmartLife cloud connections.'
    }
}

def get_profile(category: str) -> dict:
    """Get profile by category name (case-insensitive)"""
    return TARGET_PROFILES.get(category.lower())

def list_categories() -> list:
    """List all available target categories"""
    return list(TARGET_PROFILES.keys())

def get_display_name(category: str) -> str:
    """Get emoji + name for display"""
    profile = get_profile(category)
    return profile['display'] if profile else f"❓ {category}"

