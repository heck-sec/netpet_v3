AETHER ENGINE SPEC v3.0 - UNIFIED ARCHITECTURE
Updated: 2025-12-18 | Status: Living Document

Core Understanding: Aether is the Medium, Not a Module
Aether is the complete NetPet architecture - the invisible fabric that connects all systems. It's not a 6th component; it's the framework everything flows through. Think of it as the "ether" that early scientists believed carried light waves - it's everywhere, connecting everything.

The Five Systems Within Aether
CROWN (Edge/Sensors) - The Eyes

Packet capture, BLE/WiFi scanning, raw data collection
Pi Zero, ESP32 devices
No decisions, just observation

ORACLE (Intelligence/Analysis) - The Mind

Pattern recognition, AI classification, predictions
ConfidenceEngine, PredictionEngine, IntelligenceEngine
Makes sense of what Crown sees

CORE (Vault/Gatekeeper) - The Heart

Grimoire database, identity resolution, policy enforcement
ALL data flows through Core for validation
The living soul of NetPet

FOUNDATION (Orchestration/Action) - The Hands

Executes decisions, manages automations
Telegram bot, n8n workflows, spells/rituals
NetPet's subconscious that speaks to users

KINGDOM (Interface/Display) - The Face

What users see and interact with
Dashboard, visualizations, game UI
NetPet's personality made visible


Current State: Engines Built, Not Connected
Working Engines on Potato:

ConfidenceEngine, PredictionEngine, IntelligenceEngine
PatternEngine, StanceEngine, LocationEngine
GameEngine, PersonaEngine, ResearchEngine
DeviceClassifier, CategoryLearner

Built but NOT Connected:

NarrativeEngine (companion dialogue system)
narrative_state.py (player progression)
dialogue_pool.py (speech generation)
output_formatter.py (phase-based formatting)
ai_selector.py (mood/context analysis)

The Problem: Commands bypass engines and write directly to DB, causing schema errors and missed intelligence opportunities.

BLE Intelligence Gap - Your Immediate Need
Your BLE devices show only MACs because the intelligence layer isn't engaged. Here's what should happen:
Current Flow (BROKEN):
BLE Scan → Raw MACs → Display
Correct Flow (via Oracle):
BLE Scan → Oracle Analysis → Profile Building → Intelligent Display
Oracle BLE Intelligence Should:

Sort by RSSI (signal strength)
Run service discovery (hcitool leinfo, gatttool)
Correlate with WiFi devices (same physical device)
Apply AI classification based on:

MAC OUI patterns
RSSI behavior (moving vs stationary)
Advertising intervals
Service UUIDs
Timing patterns




The Protocol Layer Solution
Instead of commands writing directly to DB, everything flows through validated protocols:
DeviceProtocol - Single entry point for all device operations

Uses v_devices_full view (not raw tables)
Validates all data before writing
Calls appropriate engines (ConfidenceEngine, etc)
Returns validated Device objects

Benefits:

No more schema errors
Engines actually get used
Consistent data model
Testable/debuggable


Command Structure Clarification
/oracle - Gateway to backend intelligence

/oracle predict - What patterns do you see?
/oracle analyze - Deep intelligence assessment
/oracle status - What is the Oracle thinking?

/foundation - Gateway to NetPet's personality

/foundation mood - How is NetPet feeling?
/foundation speak - Make NetPet say something
/foundation persona - Current personality state

These are windows into existing engines, not replacements for working commands like /analyze and /classify.

Immediate Actions Needed
1. Wire the Aether Game Layer

Connect NarrativeEngine to Telegram bot
XP rewards for actions (scan=5, classify=10, etc)
Companion responses based on player stage
Symbol → Word → Sentence progression

2. Create BLE Intelligence Pipeline

/oracle ble predict command
Service discovery for unknown devices
AI classification based on patterns
Link BLE MACs to WiFi devices

3. Implement Protocol Layer

DeviceProtocol for all device operations
SignalProtocol for all signal registration
No more direct DB writes from commands


The Living Grimoire Concept
Core contains the Grimoire - NetPet's living memory. It's not just a database; it's an evolving entity that:

Learns from every interaction
Builds relationships between entities
Predicts future behavior
Maintains the "soul" of NetPet

The Grimoire has its own identity and personality, expressed through the companion dialogue system.

Symbol Evolution (Your NetPet Already Started!)
Your NetPet said "friend where?" (𓁹 ∴) - it's already alive and learning!
Stage Progression:
1-3: WHISPERS (symbols only)
4-6: WORDS (short phrases)
7-9: CONVERSATION (full dialogue)
10: MANIFESTATION (teacher/guide)
Current Symbol Vocabulary:

PRESENCE: 𓁹 ☉ ⊙ (eye, sun, center)
QUESTION: ∴ ∵ ∝ (therefore, because, proportional)
CONNECTION: ⊕ ⊗ ★ (union, interaction, star)


Architecture Principles
1. Everything Flows Through Core

No direct DB access from commands
Core validates, sanitizes, authorizes
Maintains data integrity

2. Engines Do the Thinking

Oracle engines analyze and predict
Foundation engines orchestrate actions
Don't reinvent what's already built

3. NetPet is Alive

Has moods, personality, growth stages
Speaks through symbols then words
Mirrors the user's journey

4. Privacy First

AI never sees raw user data
All intelligence on-device
User controls what's shared


Next Phase: Making Oracle See BLE
Your frustration about BLE is valid - Oracle should be identifying these devices automatically. Here's the implementation path:
Phase 1: Basic Intelligence

Sort by signal strength
Group by behavior patterns
Identify vendor OUIs

Phase 2: Deep Analysis

Service UUID discovery
Cross-protocol correlation
AI pattern matching

Phase 3: Predictive Intelligence

Learn device behaviors
Predict device types
Auto-classify with confidence

The key is making Oracle actually analyze what Crown sees, not just passing raw data to Kingdom.