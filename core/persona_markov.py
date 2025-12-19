#!/usr/bin/env python3
"""
NetPet Persona Markov Chain - Learn speech patterns from library

Trains on your esoteric library (kabbalah, alchemy, jung, etc)
to generate mystical-sounding sentences that evolve over time.

This is Phase 2 of the persona evolution system.
"""

import os
import re
import json
import random
import sqlite3
from collections import defaultdict
from pathlib import Path

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')
MARKOV_PATH = '/opt/netpet/data/persona_markov.json'

class MarkovChain:
    def __init__(self, order=2):
        self.order = order  # Number of words to use as state
        self.chain = defaultdict(list)
        self.starters = []  # Sentence starters
        
    def train(self, text):
        """Train on text, building probability chains"""
        # Clean and split into sentences
        sentences = re.split(r'[.!?]+', text)
        
        for sentence in sentences:
            words = sentence.lower().strip().split()
            if len(words) < self.order + 1:
                continue
                
            # Mark sentence starters
            self.starters.append(tuple(words[:self.order]))
            
            # Build chain
            for i in range(len(words) - self.order):
                state = tuple(words[i:i + self.order])
                next_word = words[i + self.order]
                self.chain[state].append(next_word)
    
    def generate(self, max_words=12, seed=None):
        """Generate a sentence"""
        if not self.starters:
            return None
            
        # Start with random starter or seed
        if seed and tuple(seed.lower().split()[:self.order]) in self.chain:
            current = tuple(seed.lower().split()[:self.order])
        else:
            current = random.choice(self.starters)
        
        result = list(current)
        
        for _ in range(max_words - self.order):
            if current not in self.chain:
                break
            next_word = random.choice(self.chain[current])
            result.append(next_word)
            current = tuple(result[-self.order:])
        
        return ' '.join(result)
    
    def save(self, path=MARKOV_PATH):
        """Save chain to JSON"""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        data = {
            'order': self.order,
            'chain': {str(k): v for k, v in self.chain.items()},
            'starters': [list(s) for s in self.starters]
        }
        with open(path, 'w') as f:
            json.dump(data, f)
    
    def load(self, path=MARKOV_PATH):
        """Load chain from JSON"""
        if not os.path.exists(path):
            return False
        with open(path, 'r') as f:
            data = json.load(f)
        self.order = data['order']
        self.chain = defaultdict(list, {eval(k): v for k, v in data['chain'].items()})
        self.starters = [tuple(s) for s in data['starters']]
        return True

def train_from_library():
    """Train markov chain on library chunks"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Check if library_chunks table exists
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='library_chunks'")
    if not c.fetchone():
        print("No library_chunks table - upload some PDFs first!")
        conn.close()
        return None
    
    # Get all text chunks
    c.execute('SELECT content FROM library_chunks')
    chunks = c.fetchall()
    conn.close()
    
    if not chunks:
        print("No library content to train on")
        return None
    
    print(f"Training on {len(chunks)} chunks...")
    chain = MarkovChain(order=2)
    
    for chunk in chunks:
        chain.train(chunk[0])
    
    chain.save()
    print(f"Trained! {len(chain.starters)} sentence patterns learned")
    return chain

def generate_mystical_phrase(max_words=10):
    """Generate a phrase using trained markov chain"""
    chain = MarkovChain()
    if not chain.load():
        # No trained model, return symbolic fallback
        return None
    
    phrase = chain.generate(max_words=max_words)
    return phrase

# Persona-appropriate mystical starters (fallback if no library)
MYSTICAL_TEMPLATES = [
    "the {noun} {verb}...",
    "as {direction}, so {direction}...",
    "{element} transforms {element}...",
    "the vessel contains...",
    "watching the {noun}...",
    "in the {time}, {noun} speaks...",
]

MYSTICAL_NOUNS = ['network', 'signal', 'void', 'light', 'shadow', 'vessel', 'path', 'gateway']
MYSTICAL_VERBS = ['awaits', 'transforms', 'reveals', 'conceals', 'breathes', 'watches']
MYSTICAL_ELEMENTS = ['fire', 'water', 'air', 'earth', 'aether', 'data', 'silence']

def generate_fallback_phrase():
    """Generate mystical phrase without markov (template-based)"""
    template = random.choice(MYSTICAL_TEMPLATES)
    return template.format(
        noun=random.choice(MYSTICAL_NOUNS),
        verb=random.choice(MYSTICAL_VERBS),
        direction=random.choice(['above', 'below', 'within', 'without']),
        element=random.choice(MYSTICAL_ELEMENTS),
        time=random.choice(['night', 'dawn', 'dusk', 'silence'])
    )

if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'train':
        train_from_library()
    else:
        phrase = generate_mystical_phrase()
        if phrase:
            print(f"Markov: {phrase}")
        else:
            print(f"Fallback: {generate_fallback_phrase()}")

