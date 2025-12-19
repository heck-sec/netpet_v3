#!/usr/bin/env python3
"""
Load seed classification rules into database
"""

import sqlite3
import json
import sys
from pathlib import Path

def load_seed_rules(db_path: str = "/opt/netpet/db/grimoire.db", 
                    rules_file: str = "/opt/netpet/data/signatures/seed_classification_rules.json"):
    """Load seed rules from JSON file into database"""
    
    # Read rules file
    with open(rules_file, 'r') as f:
        data = json.load(f)
    
    rules = data.get('rules', [])
    
    if not rules:
        print("❌ No rules found in file")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    loaded = 0
    skipped = 0
    
    try:
        for rule in rules:
            rule_name = rule['rule_name']
            pattern = json.dumps(rule['pattern'])
            classification = json.dumps(rule['classification'])
            confidence = rule['confidence']
            source = rule.get('source', 'seed')
            
            # Check if rule already exists
            cursor.execute("""
                SELECT id FROM classification_rules
                WHERE rule_name = ?
            """, (rule_name,))
            
            if cursor.fetchone():
                print(f"⏭️  Skipping existing rule: {rule_name}")
                skipped += 1
                continue
            
            # Insert rule
            cursor.execute("""
                INSERT INTO classification_rules 
                (rule_name, pattern, classification, confidence, source, enabled)
                VALUES (?, ?, ?, ?, ?, 1)
            """, (rule_name, pattern, classification, confidence, source))
            
            print(f"✅ Loaded: {rule_name} (confidence: {confidence})")
            loaded += 1
        
        conn.commit()
        print(f"\n🎉 Loaded {loaded} rules, skipped {skipped} existing")
    
    except Exception as e:
        conn.rollback()
        print(f"❌ Error loading rules: {e}")
        raise
    
    finally:
        conn.close()

if __name__ == "__main__":
    db_path = sys.argv[1] if len(sys.argv) > 1 else "/opt/netpet/db/grimoire.db"
    rules_file = sys.argv[2] if len(sys.argv) > 2 else "/opt/netpet/data/signatures/seed_classification_rules.json"
    
    print(f"📂 Database: {db_path}")
    print(f"📄 Rules file: {rules_file}")
    print()
    
    load_seed_rules(db_path, rules_file)

