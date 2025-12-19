#!/usr/bin/env python3
"""Patch telegram_bot.py to add category learning to /classify command"""

import re

TELEGRAM_BOT_PATH = '/opt/netpet/scripts/telegram_bot.py'

# Read the file
with open(TELEGRAM_BOT_PATH, 'r') as f:
    content = f.read()

# Find the conn.commit() in handle_classify_command and add learning code after it
old_block = '''        conn.commit()

        # Build success message'''

new_block = '''        conn.commit()

        # Learn category patterns from this classification
        learned_info = None
        if category:
            try:
                from core.category_learner import learn_from_classification, init_tables
                init_tables(conn)
                cursor.execute("SELECT d.mac, d.vendor FROM devices d WHERE d.id = ?", (device_id,))
                row = cursor.fetchone()
                if row:
                    device_for_learning = {
                        "mac": row[0], 
                        "vendor": row[1], 
                        "hostname": hostname_override, 
                        "custom_name": custom_name, 
                        "model": device_model
                    }
                    learned_info = learn_from_classification(conn, device_for_learning, category)
            except Exception as e:
                logger.warning(f"Category learning failed: {e}")

        # Build success message'''

if old_block in content:
    content = content.replace(old_block, new_block)
    print("✓ Added learning code after conn.commit()")
else:
    print("✗ Could not find conn.commit() block to patch")

# Find where msg is sent and add learned info before it
old_msg_block = '''        if ownership:
            msg += f"<b>Ownership:</b> {ownership}\\n"

        send_telegram_message(msg)'''

new_msg_block = '''        if ownership:
            msg += f"<b>Ownership:</b> {ownership}\\n"
        
        # Show learned patterns info
        if learned_info and learned_info.get('patterns_learned'):
            patterns_count = len(learned_info['patterns_learned'])
            msg += f"\\n🧠 <b>Learned:</b> {patterns_count} patterns"
            if not learned_info.get('is_active'):
                sc = learned_info['sample_count']
                ms = learned_info['min_samples']
                msg += f" ({sc}/{ms} to activate)"

        send_telegram_message(msg)'''

if old_msg_block in content:
    content = content.replace(old_msg_block, new_msg_block)
    print("✓ Added learned info to success message")
else:
    print("✗ Could not find msg block to patch")

# Write back
with open(TELEGRAM_BOT_PATH, 'w') as f:
    f.write(content)

print("Done!")

