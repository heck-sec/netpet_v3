#!/bin/bash
# NetPet Phase II - External Fingerprinting Fix Deployment
# Fixes field name mismatch and adds comprehensive logging

set -e

REMOTE="root@100.72.32.3"
LOCAL_BASE="/Users/gravydesignco/Projects/_SYNC/netpet_v2"
REMOTE_BASE="/opt/netpet"

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  NetPet Phase II - External Fingerprinting Fix                ║"
echo "║  Fixing service field name mismatch + adding logging          ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# Step 1: Create logs directory
echo "📁 Step 1: Ensure logs directory exists..."
ssh $REMOTE "mkdir -p $REMOTE_BASE/logs && chmod 755 $REMOTE_BASE/logs"
echo "✅ Logs directory ready"
echo ""

# Step 2: Deploy fixed files
echo "📤 Step 2: Deploy fixed files..."
echo "  → telegram_bot_v6.py (fixed 'service' field name)"
scp $LOCAL_BASE/scripts/telegram_bot_v6.py $REMOTE:$REMOTE_BASE/scripts/telegram_bot.py

echo "  → investigation_suite.py (added logging)"
scp $LOCAL_BASE/core/investigation_suite.py $REMOTE:$REMOTE_BASE/core/

echo "  → external_fingerprinter.py (already has logging)"
scp $LOCAL_BASE/core/external_fingerprinter.py $REMOTE:$REMOTE_BASE/core/
echo "✅ Files deployed"
echo ""

# Step 3: Test external fingerprinter directly
echo "🧪 Step 3: Test external fingerprinter..."
ssh $REMOTE "cd $REMOTE_BASE && python3 -c \"
from core.external_fingerprinter import ExternalFingerprinter
fp = ExternalFingerprinter()
result = fp.fingerprint_device('192.168.1.82', '9C:13:9E:A0:A9:20')
print('Services found:', len(result.get('services', [])))
for svc in result.get('services', []):
    print(f\\\"  - Port {svc['port']}: {svc['service']}\\\")
\""
echo ""

# Step 4: Restart services
echo "🔄 Step 4: Restart NetPet services..."
ssh $REMOTE "systemctl restart netpet-telegram"
echo "✅ Services restarted"
echo ""

# Step 5: Check service status
echo "📊 Step 5: Check service status..."
ssh $REMOTE "systemctl status netpet-telegram --no-pager | head -15"
echo ""

# Step 6: Show recent logs
echo "📋 Step 6: Recent logs..."
ssh $REMOTE "journalctl -u netpet-telegram -n 20 --no-pager"
echo ""

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  Deployment Complete!                                          ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""
echo "✅ FIXED:"
echo "   • Service field name mismatch (was 'name', now 'service')"
echo "   • Added comprehensive logging to investigation_suite.py"
echo "   • Logs now go to /opt/netpet/logs/investigation.log"
echo ""
echo "🧪 TEST IN TELEGRAM:"
echo "   /investigate a920 -x"
echo ""
echo "📊 EXPECTED OUTPUT:"
echo "   🔬 External Fingerprinting:"
echo "     • Services: 2"
echo "       - 80/http?"
echo "       - 443/ssl/https?"
echo ""
echo "📋 CHECK LOGS:"
echo "   ssh $REMOTE 'tail -f /opt/netpet/logs/investigation.log'"
echo ""

