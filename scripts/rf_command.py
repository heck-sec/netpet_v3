"""
NetPet /rf command - YARD Stick One sub-GHz RF operations

Usage:
    /rf status          → Check hardware
    /rf flash           → Update firmware
    /rf scan [freq]     → Scan frequency (MHz)
    /rf listen [f] [s]  → Capture signals
    /rf replay          → Replay last signal
    /rf freqs           → Common frequencies
    /rf reset           → Force release device
"""

import os
import time
import subprocess
import logging
from typing import List, Callable

DB_PATH = '/opt/netpet/db/grimoire.db'
logger = logging.getLogger('netpet.rf')

def log_msg(msg: str, level: str = "INFO"):
    """Simple logging wrapper"""
    if level == "ERROR":
        logger.error(msg)
    elif level == "WARN":
        logger.warning(msg)
    else:
        logger.info(msg)


def handle_rf_command(args: List[str], send_msg: Callable, get_db: Callable):
    """
    Handle /rf command - YARD Stick One sub-GHz RF operations
    """
    # Import at function level to avoid scoping issues with nested functions
    import subprocess
    import time
    import signal

    # Check if YARD Stick One is connected
    def check_yardstick():
        try:
            result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
            if '1d50:605b' in result.stdout or 'YARD Stick' in result.stdout:
                return True
            return False
        except:
            return False

    # Check rfcat
    def check_rfcat():
        try:
            from rflib import RfCat
            return True
        except ImportError:
            return False

    # Force release USB device - kills processes and does USB reset
    def release_yardstick():
        try:
            log_msg("release_yardstick: starting", "INFO")

            # Kill any python processes holding rflib
            subprocess.run(['pkill', '-f', 'rflib'], capture_output=True, timeout=5)
            time.sleep(0.5)

            # Use usbreset for clean USB reset (works without physical unplug!)
            result = subprocess.run(['usbreset', '1d50:605b'],
                                    capture_output=True, text=True, timeout=10)
            log_msg(f"release_yardstick: usbreset stdout={repr(result.stdout)}", "INFO")

            if 'ok' in result.stdout.lower():
                time.sleep(1)  # Give device time to re-enumerate
                log_msg("release_yardstick: returning True", "INFO")
                return True

            log_msg("release_yardstick: ok not found, trying fuser fallback", "WARN")
            # Fallback: try to kill via fuser
            lsusb = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
            for line in lsusb.stdout.split('\n'):
                if '1d50:605b' in line:
                    parts = line.split()
                    bus = parts[1]
                    dev = parts[3].rstrip(':')
                    usb_path = f"/dev/bus/usb/{bus}/{dev}"
                    subprocess.run(['fuser', '-k', usb_path], capture_output=True, timeout=5)
                    log_msg("release_yardstick: fuser fallback returned True", "INFO")
                    return True
            log_msg("release_yardstick: returning False - no device found", "WARN")
            return False
        except Exception as e:
            log_msg(f"release_yardstick: exception {e}", "ERROR")
            return False

    # Auto-reset before RF operations to ensure clean state
    def ensure_yardstick_ready():
        """Reset USB and verify device is responsive"""
        if not check_yardstick():
            return False, "Device not connected"

        # Try usbreset first
        subprocess.run(['usbreset', '1d50:605b'], capture_output=True, timeout=10)
        time.sleep(1)

        return True, "Ready"

    # Check if YARD Stick is in bootloader mode (0x605c instead of 0x605b)
    def check_bootloader():
        try:
            result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
            if '1d50:605c' in result.stdout:
                return True
            return False
        except:
            return False

    # Check firmware version and health
    def check_firmware_health():
        """Returns (ok, version, message)"""
        if not check_yardstick():
            if check_bootloader():
                return (False, None, "Device in bootloader mode - needs firmware")
            return (False, None, "Device not found")

        try:
            import signal
            def timeout_handler(signum, frame):
                raise TimeoutError()

            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(8)

            try:
                from rflib import RfCat
                d = RfCat()
                config = d.reprRadioConfig()
                d.cleanup()
                signal.alarm(0)

                # Parse firmware version from config
                for line in config.split('\n'):
                    if 'Firmware rev:' in line:
                        version = line.split(':')[1].strip()
                        # Check for good firmware (0606 with SDCCv350)
                        if 'SDCCv350' in config and '0606' in version:
                            return (True, version, "Firmware OK")
                        elif '0101' in version or '0x0101' in version:
                            return (False, version, "Old firmware - update recommended")
                        else:
                            return (True, version, "Firmware OK")

                return (True, "unknown", "Could not parse version")
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

        except TimeoutError:
            return (False, None, "Timeout - device may need firmware update")
        except Exception as e:
            return (False, None, f"Error: {e}")

    if not args:
        send_msg(
            "📻 <b>RF Commands (YARD Stick One)</b>\n\n"
            "/rf status - Check hardware\n"
            "/rf flash - Update firmware\n"
            "/rf scan [freq] - Scan frequency (MHz)\n"
            "/rf listen [freq] [secs] - Capture signals\n"
            "/rf replay - Replay last signal\n"
            "/rf freqs - Common frequencies\n"
            "/rf reset - Force release device\n\n"
            "<i>💡 Default: 315 MHz (US garage/car fobs)</i>"
        )
        return

    subcommand = args[0].lower()

    # Flash firmware command
    if subcommand == 'flash':
        import glob

        FIRMWARE_URL = "https://github.com/atlas0fd00m/rfcat/releases/download/v2.0.1/RfCatYS1CCBootloader-201231.hex"
        FIRMWARE_PATH = "/opt/netpet/data/firmware/RfCatYS1CCBootloader.hex"

        # Ensure firmware directory exists
        os.makedirs("/opt/netpet/data/firmware", exist_ok=True)

        # Check current state
        in_bootloader = check_bootloader()
        in_normal = check_yardstick()

        if not in_bootloader and not in_normal:
            send_msg(
                "📻 <b>YARD Stick One not detected</b>\n\n"
                "1. Plug in the device normally, OR\n"
                "2. For forced flash: short pins 7+9 while plugging in\n\n"
                "<i>Pins 7+9 = bootloader mode</i>"
            )
            return

        # If in normal mode, check if firmware needs updating
        if in_normal and not in_bootloader:
            ok, version, msg = check_firmware_health()
            if ok:
                send_msg(
                    f"📻 <b>Firmware is already up to date</b>\n\n"
                    f"Version: {version}\n\n"
                    f"<i>To force reflash, short pins 7+9 while plugging in</i>"
                )
                return
            else:
                send_msg(
                    f"📻 <b>Firmware update needed</b>\n\n"
                    f"Status: {msg}\n\n"
                    "To update:\n"
                    "1. Unplug the YARD Stick\n"
                    "2. Short pins 7 and 9 on the header\n"
                    "3. Plug in while shorted\n"
                    "4. Run /rf flash again"
                )
                return

        # We're in bootloader mode - proceed with flash
        send_msg("📻 <b>Flashing firmware...</b>\n\n<i>Do not unplug the device!</i>")

        # Download firmware if not present
        if not os.path.exists(FIRMWARE_PATH):
            send_msg("📻 Downloading firmware...")
            try:
                result = subprocess.run(
                    ['curl', '-L', '-o', FIRMWARE_PATH, FIRMWARE_URL],
                    capture_output=True, text=True, timeout=60
                )
                if result.returncode != 0:
                    send_msg(f"📻 ❌ Failed to download firmware:\n<code>{result.stderr}</code>")
                    return
            except Exception as e:
                send_msg(f"📻 ❌ Download error: {e}")
                return

        # Find the bootloader serial device
        serial_devices = glob.glob('/dev/ttyACM*') + glob.glob('/dev/ttyUSB*')
        if not serial_devices:
            send_msg(
                "📻 ❌ No serial device found\n\n"
                "<i>Make sure device is in bootloader mode (pins 7+9 shorted)</i>"
            )
            return

        serial_port = serial_devices[0]

        # Flash sequence: erase_all -> download -> run
        try:
            # Step 1: Erase all
            send_msg(f"📻 Step 1/3: Erasing flash...")
            result = subprocess.run(
                ['rfcat_bootloader', serial_port, 'erase_all'],
                capture_output=True, text=True, timeout=30
            )
            if result.returncode != 0:
                send_msg(f"📻 ❌ Erase failed:\n<code>{result.stderr}</code>")
                return

            time.sleep(1)

            # Step 2: Download firmware
            send_msg(f"📻 Step 2/3: Writing firmware...")
            result = subprocess.run(
                ['rfcat_bootloader', serial_port, 'download', FIRMWARE_PATH],
                capture_output=True, text=True, timeout=120
            )
            if result.returncode != 0:
                send_msg(f"📻 ❌ Write failed:\n<code>{result.stderr}</code>")
                return

            time.sleep(1)

            # Step 3: Run firmware
            send_msg(f"📻 Step 3/3: Starting firmware...")
            result = subprocess.run(
                ['rfcat_bootloader', serial_port, 'run'],
                capture_output=True, text=True, timeout=10
            )

            time.sleep(3)

            # Verify device comes back in normal mode
            if check_yardstick():
                ok, version, msg = check_firmware_health()
                send_msg(
                    f"📻 ✅ <b>Firmware flashed successfully!</b>\n\n"
                    f"Version: {version}\n\n"
                    f"<i>YARD Stick One is ready to use</i>"
                )
            else:
                send_msg(
                    "📻 ⚠️ Flash completed but device not responding\n\n"
                    "1. Unplug and replug the device (no pin shorting)\n"
                    "2. Run /rf status to verify"
                )

        except subprocess.TimeoutExpired:
            send_msg("📻 ❌ Flash timeout - try again")
        except FileNotFoundError:
            send_msg(
                "📻 ❌ rfcat_bootloader not found\n\n"
                "<code>pip install rfcat</code>"
            )
        except Exception as e:
            send_msg(f"📻 ❌ Flash error: {e}")

        return

    # Reset command - force release USB
    if subcommand == 'reset':
        send_msg("📻 Resetting YARD Stick One...")
        if release_yardstick():
            time.sleep(2)
            if check_yardstick():
                send_msg("📻 ✅ YARD Stick One reset complete\n\n<i>Try your command again</i>")
            else:
                send_msg("📻 ⚠️ Reset attempted but device not found\n\n<i>Try unplugging/replugging</i>")
        else:
            send_msg("📻 ❌ Could not reset device")
        return

    if subcommand == 'status':
        send_msg("📻 Checking YARD Stick One...")

        has_device = check_yardstick()
        has_rfcat = check_rfcat()

        if not has_device:
            send_msg("📻 YARD Stick One not detected\n\nPlug in the device")
            return

        if not has_rfcat:
            send_msg("📻 ❌ rfcat not installed\n\n<code>pip install rfcat</code>")
            return

        try:
            import signal

            def timeout_handler(signum, frame):
                raise TimeoutError("YARD Stick connection timed out")

            # Set 10 second timeout for connection
            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(10)

            try:
                from rflib import RfCat
                d = RfCat()
                config = d.reprRadioConfig()
                d.cleanup()
                signal.alarm(0)  # Cancel alarm

                # Parse firmware version from config
                firmware_ver = "unknown"
                compiler = ""
                bootloader = ""
                for line in config.split('\n'):
                    if 'Firmware rev:' in line:
                        firmware_ver = line.split(':')[1].strip().replace("b'", "").replace("'", "").replace("\\x00", "")
                    elif 'Compiler:' in line:
                        compiler = line.split(':')[1].strip().replace("b'", "").replace("'", "").replace("\\x00", "")
                    elif 'Bootloader:' in line:
                        bootloader = line.split(':')[1].strip()

                # Check firmware health
                fw_status = "✅" if "0606" in firmware_ver or "SDCCv350" in compiler else "⚠️"

                msg = (
                    "📻 <b>YARD Stick One Status</b>\n\n"
                    f"{fw_status} <b>Firmware:</b> {firmware_ver}\n"
                    f"✅ <b>Compiler:</b> {compiler}\n"
                    f"✅ <b>Bootloader:</b> {bootloader}\n"
                    "✅ <b>rfcat:</b> Installed\n\n"
                    "<b>Capabilities:</b>\n"
                    "• 300-348 MHz, 391-464 MHz, 782-928 MHz\n"
                    "• RX/TX up to 500 kbps\n"
                    "• ASK, FSK, GFSK, MSK, OOK modulation\n\n"
                    "<i>Ready for sub-GHz operations!</i>"
                )
                send_msg(msg)
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

        except TimeoutError:
            release_yardstick()  # Auto-release on timeout
            send_msg("📻 ⚠️ YARD Stick connection timed out\n\n<i>Try /rf reset or unplug/replug</i>")
        except Exception as e:
            send_msg(f"📻 Error connecting to YARD Stick: {e}")

    elif subcommand == 'reset':
        log_msg("RF reset requested", "INFO")
        send_msg("📻 Resetting YARD Stick USB...")

        try:
            # Kill any stuck processes
            subprocess.run(['pkill', '-9', '-f', 'rflib'], capture_output=True, timeout=3)
            subprocess.run(['pkill', '-9', '-f', 'rfcat'], capture_output=True, timeout=3)
            time.sleep(0.5)

            # Try usbreset
            result = subprocess.run(['usbreset', '1d50:605b'], capture_output=True, text=True, timeout=5)

            if result.returncode == 0:
                log_msg("USB reset successful", "INFO")
                time.sleep(1)

                # Verify device responds
                from rflib import RfCat
                d = RfCat()
                d.ping()
                d.cleanup()

                send_msg("📻 ✅ YARD Stick reset successful!\n\n<i>Ready for commands</i>")
            else:
                log_msg(f"USB reset failed: {result.stderr}", "ERROR")
                send_msg(f"📻 ⚠️ Reset failed\n\n<i>Try unplugging and replugging</i>")
        except subprocess.TimeoutExpired:
            log_msg("USB reset timed out", "ERROR")
            send_msg("📻 ⚠️ Reset timed out - device may be stuck\n\n<i>Physical unplug required</i>")
        except Exception as e:
            log_msg(f"USB reset error: {e}", "ERROR")
            send_msg(f"📻 Reset error: {e}")

    elif subcommand == 'freqs':
        msg = (
            "📻 <b>Common Sub-GHz Frequencies</b>\n\n"
            "<b>🚗 Automotive:</b>\n"
            "• 315 MHz - US car fobs\n"
            "• 433.92 MHz - EU car fobs\n"
            "• 868 MHz - EU keyless entry\n\n"
            "<b>🏠 Home:</b>\n"
            "• 315 MHz - US garage doors\n"
            "• 433.92 MHz - EU garage/remotes\n"
            "• 868 MHz - EU smart home\n"
            "• 915 MHz - US LoRa/Z-Wave\n\n"
            "<b>📡 ISM Bands:</b>\n"
            "• 315 MHz (US)\n"
            "• 433 MHz (EU/Asia)\n"
            "• 868 MHz (EU)\n"
            "• 915 MHz (US/AU)\n\n"
            "<i>Use: /rf scan 433.92</i>"
        )
        send_msg(msg)

    elif subcommand == 'scan':
        log_msg(f"RF scan requested", "INFO")

        if not check_yardstick():
            log_msg("RF scan: YARD Stick not connected", "WARN")
            send_msg("📻 YARD Stick One not connected")
            return

        # Parse frequency and duration: /rf scan [freq] [duration]
        freq_mhz = 315.0  # US default
        scan_duration = 10  # Default 10 seconds

        if len(args) > 1:
            try:
                freq_mhz = float(args[1])
            except ValueError:
                pass
        if len(args) > 2:
            try:
                scan_duration = int(args[2])
            except ValueError:
                pass

        freq_hz = int(freq_mhz * 1_000_000)

        send_msg(f"📻 Scanning {freq_mhz} MHz for {scan_duration}s...")
        log_msg(f"RF scan: {freq_mhz} MHz, {scan_duration}s", "INFO")

        try:
            # Kill any stuck rflib processes first
            subprocess.run(['pkill', '-9', '-f', 'rflib'], capture_output=True, timeout=3)
            time.sleep(0.3)

            # Try usbreset with short timeout (don't block if stuck)
            try:
                subprocess.run(['usbreset', '1d50:605b'], capture_output=True, timeout=3)
                time.sleep(0.5)
            except subprocess.TimeoutExpired:
                log_msg("usbreset timed out, continuing anyway", "WARN")

            def timeout_handler(signum, frame):
                raise TimeoutError("Scan timed out")

            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(scan_duration + 10)  # Hard timeout = duration + 10s buffer

            try:
                from rflib import RfCat, MOD_ASK_OOK
                d = RfCat()
                d.setFreq(freq_hz)
                d.setMdmModulation(MOD_ASK_OOK)
                d.setMdmDRate(4800)

                # Collect ALL RSSI samples (not just above threshold)
                all_rssi = []
                start = time.time()

                while time.time() - start < scan_duration:
                    try:
                        raw_rssi = d.getRSSI()
                        # Convert bytes to int if needed
                        if isinstance(raw_rssi, bytes):
                            rssi_val = int.from_bytes(raw_rssi, 'big', signed=True)
                            # CC1111 RSSI offset correction
                            rssi_dbm = (rssi_val / 2) - 74
                        else:
                            rssi_dbm = raw_rssi
                        all_rssi.append(rssi_dbm)
                        time.sleep(0.05)  # 50ms = 20 samples/sec
                    except:
                        break

                d.cleanup()
                signal.alarm(0)

                if all_rssi:
                    avg_rssi = sum(all_rssi) / len(all_rssi)
                    max_rssi = max(all_rssi)
                    min_rssi = min(all_rssi)

                    # Detect activity: significant variance or high peaks
                    variance = max_rssi - min_rssi
                    has_activity = max_rssi > -70 or variance > 15

                    if has_activity:
                        msg = (
                            f"📻 <b>Activity detected at {freq_mhz} MHz!</b>\n\n"
                            f"<b>Samples:</b> {len(all_rssi)}\n"
                            f"<b>Peak:</b> {max_rssi:.1f} dBm\n"
                            f"<b>Avg:</b> {avg_rssi:.1f} dBm\n"
                            f"<b>Floor:</b> {min_rssi:.1f} dBm\n"
                            f"<b>Variance:</b> {variance:.1f} dB\n\n"
                            f"<i>Use /rf listen {freq_mhz} to capture</i>"
                        )
                    else:
                        msg = (
                            f"📻 <b>Quiet at {freq_mhz} MHz</b>\n\n"
                            f"<b>Samples:</b> {len(all_rssi)}\n"
                            f"<b>Noise floor:</b> {avg_rssi:.1f} dBm\n"
                            f"<b>Range:</b> {min_rssi:.1f} to {max_rssi:.1f} dBm\n\n"
                            f"<i>No significant activity detected</i>"
                        )
                else:
                    msg = f"📻 No RSSI data at {freq_mhz} MHz\n\n<i>Device may need reset</i>"

                send_msg(msg)

            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

        except TimeoutError as e:
            log_msg(f"RF scan timeout: {e}", "ERROR")
            release_yardstick()
            send_msg(f"📻 Scan timed out\n\n<i>Try /rf reset</i>")
        except Exception as e:
            log_msg(f"RF scan error: {e}", "ERROR")
            import traceback
            log_msg(traceback.format_exc(), "ERROR")
            release_yardstick()
            send_msg(f"📻 Scan error: {e}")

    elif subcommand == 'listen':
        if not check_yardstick():
            send_msg("📻 YARD Stick One not connected")
            return

        freq_mhz = float(args[1]) if len(args) > 1 else 315.0
        duration = int(args[2]) if len(args) > 2 else 10
        duration = min(duration, 30)  # Max 30 seconds

        freq_hz = int(freq_mhz * 1_000_000)

        send_msg(f"📻 Listening on {freq_mhz} MHz for {duration}s...\n\n<i>Press remote/fob now!</i>")

        try:
            def timeout_handler(signum, frame):
                raise TimeoutError("Listen timed out")

            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(duration + 10)  # Hard timeout = duration + 10s buffer

            try:
                from rflib import RfCat, MOD_ASK_OOK
                d = RfCat()
                d.setFreq(freq_hz)
                d.setMdmModulation(MOD_ASK_OOK)
                d.setMdmDRate(4800)
                d.lowball(1)

                captures = []
                start = time.time()

                while time.time() - start < duration:
                    try:
                        data, ts = d.RFrecv(timeout=500)
                        if data and len(data) > 4:
                            captures.append({
                                'data': data,
                                'hex': data.hex(),
                                'time': round(time.time() - start, 2)
                            })
                    except:
                        time.sleep(0.1)  # Brief pause on timeout

                d.cleanup()
                signal.alarm(0)

                if captures:
                    # Save last capture for replay
                    conn = get_db_connection()
                    if conn:
                        try:
                            conn.execute('''
                                INSERT OR REPLACE INTO device_metadata (key, value, updated_at)
                                VALUES ('rf_last_capture', ?, datetime('now'))
                            ''', (json.dumps({
                                'freq': freq_mhz,
                                'data': captures[-1]['hex'],
                                'captures': len(captures)
                            }),))
                            conn.commit()
                            conn.close()
                        except:
                            pass

                    msg = f"📻 <b>Captured {len(captures)} signals!</b>\n\n"
                    msg += f"<b>Frequency:</b> {freq_mhz} MHz\n\n"
                    for i, cap in enumerate(captures[:5], 1):
                        msg += f"{i}. t={cap['time']}s | {len(cap['data'])}B\n"
                        msg += f"   <code>{cap['hex'][:32]}...</code>\n"
                    msg += f"\n<i>Use /rf replay to retransmit last signal</i>"
                else:
                    msg = f"📻 No signals captured at {freq_mhz} MHz\n\n<i>No transmission detected during {duration}s window</i>"

                send_msg(msg)

            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

        except TimeoutError:
            release_yardstick()  # Auto-release on timeout
            send_msg(f"📻 Listen timed out\n\n<i>Try /rf reset or unplug/replug</i>")
        except Exception as e:
            send_msg(f"📻 Listen error: {e}")

    elif subcommand == 'replay':
        if not check_yardstick():
            send_msg("📻 YARD Stick One not connected")
            return

        # Get last capture from db
        conn = get_db_connection()
        if not conn:
            send_msg("📻 No captured signal to replay")
            return

        try:
            row = conn.execute('''
                SELECT value FROM device_metadata WHERE key = 'rf_last_capture'
            ''').fetchone()
            conn.close()

            if not row:
                send_msg("📻 No captured signal to replay\n\nUse /rf listen first")
                return

            capture = json.loads(row[0])
            freq_mhz = capture['freq']
            data_hex = capture['data']
            data = bytes.fromhex(data_hex)
            freq_hz = int(freq_mhz * 1_000_000)

            send_msg(f"📻 Replaying signal on {freq_mhz} MHz...\n\n<code>{data_hex[:32]}...</code>")

            from rflib import RfCat, MOD_ASK_OOK
            d = RfCat()
            d.setFreq(freq_hz)
            d.setMdmModulation(MOD_ASK_OOK)
            d.setMdmDRate(4800)
            d.setMaxPower()

            # Transmit 3 times
            for _ in range(3):
                d.RFxmit(data)
                time.sleep(0.1)

            d.cleanup()

            send_msg(f"📻 ✅ Signal transmitted!\n\n<i>Replayed on {freq_mhz} MHz (3x)</i>")

        except Exception as e:
            send_msg(f"📻 Replay error: {e}")

    else:
        send_msg(f"❌ Unknown RF subcommand: {subcommand}\n\nUse /rf for help")


