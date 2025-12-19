#!/usr/bin/env node
// Get current astro data for NetPet

const fs = require('fs');

// Import your lunar utils (adjust path if needed)
const lunarPath = '/opt/netpet/lunar-utils.ts'; // Where is this file?

// For now, mock data - we'll integrate real lunar-utils next
const now = new Date();
const output = {
  moon: "Waxing Crescent 34%",
  planetary_hour: "Venus",
  zodiac: "Scorpio",
  timestamp: now.toISOString()
};

console.log(JSON.stringify(output));
