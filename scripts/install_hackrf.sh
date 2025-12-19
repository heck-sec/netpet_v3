#!/bin/bash
# Install HackRF tools on Le Potato (Debian/Ubuntu)

echo "🔧 Installing HackRF One support..."

# Update package list
echo "📦 Updating package list..."
sudo apt-get update

# Install HackRF tools
echo "📡 Installing hackrf package..."
sudo apt-get install -y hackrf

# Install GNU Radio (optional but useful)
read -p "Install GNU Radio? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "📻 Installing GNU Radio..."
    sudo apt-get install -y gnuradio
fi

# Check if HackRF is connected
echo ""
echo "🔍 Checking for HackRF device..."
if hackrf_info > /dev/null 2>&1; then
    echo "✅ HackRF One detected!"
    echo ""
    hackrf_info
else
    echo "⚠️  HackRF not detected. Please:"
    echo "   1. Connect HackRF via USB"
    echo "   2. Run: hackrf_info"
fi

echo ""
echo "✅ Installation complete!"
echo ""
echo "📋 Available commands:"
echo "   hackrf_info          - Show device info"
echo "   hackrf_sweep         - Frequency sweep"
echo "   hackrf_transfer      - Record/transmit RF"
echo ""
echo "🧪 Test with: hackrf_info"
