#!/usr/bin/env python3
"""
Train Markov Chain from ChromaDB library chunks

Pulls text from the Mac ChromaDB server and trains the persona Markov chain.
Run this periodically to update the mystical speech patterns.
"""
import os
import sys
import requests
import random

sys.path.insert(0, '/opt/netpet')
from core.persona_markov import MarkovChain, MARKOV_PATH

# ChromaDB server on Mac
CHROMA_SERVER = os.environ.get('CHROMA_SERVER', 'http://192.168.1.X:8765')  # Update IP
COLLECTION_NAME = 'netpet_library'
SAMPLE_SIZE = 5000  # Don't train on ALL 103k chunks - sample for variety


def get_random_chunks(n: int = SAMPLE_SIZE) -> list:
    """
    Get random sample of chunks from ChromaDB
    
    Args:
        n: Number of chunks to sample
        
    Returns:
        List of text chunks
    """
    try:
        # Query ChromaDB for random chunks
        # Since ChromaDB doesn't have random sampling, we'll query with common words
        common_seeds = [
            'the', 'consciousness', 'spirit', 'soul', 'light', 'shadow',
            'transformation', 'wisdom', 'knowledge', 'truth', 'path',
            'energy', 'mind', 'body', 'nature', 'divine', 'sacred',
            'symbol', 'archetype', 'dream', 'vision', 'meditation'
        ]
        
        all_chunks = []
        
        for seed in common_seeds:
            response = requests.post(
                f"{CHROMA_SERVER}/search",
                json={
                    "query": seed,
                    "n_results": n // len(common_seeds),
                    "collection": COLLECTION_NAME
                },
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                if 'documents' in data and data['documents']:
                    all_chunks.extend(data['documents'][0])
        
        # Deduplicate and shuffle
        unique_chunks = list(set(all_chunks))
        random.shuffle(unique_chunks)
        
        return unique_chunks[:n]
        
    except Exception as e:
        print(f"Error fetching chunks: {e}")
        return []


def train_from_chroma():
    """Train Markov chain from ChromaDB chunks"""
    print(f"🔮 Fetching chunks from ChromaDB ({CHROMA_SERVER})...")
    
    chunks = get_random_chunks(SAMPLE_SIZE)
    
    if not chunks:
        print("❌ No chunks retrieved. Check ChromaDB server.")
        return None
    
    print(f"📚 Training on {len(chunks)} chunks...")
    
    chain = MarkovChain(order=2)
    
    for i, chunk in enumerate(chunks):
        chain.train(chunk)
        if (i + 1) % 500 == 0:
            print(f"   Processed {i + 1}/{len(chunks)}...")
    
    chain.save(MARKOV_PATH)
    print(f"✅ Trained! {len(chain.starters)} sentence patterns learned")
    print(f"   Saved to: {MARKOV_PATH}")
    
    # Generate sample
    print("\n🎲 Sample generations:")
    for _ in range(5):
        phrase = chain.generate(max_words=12)
        if phrase:
            print(f"   ∴ {phrase}")
    
    return chain


def test_generation():
    """Test loading and generating from saved model"""
    chain = MarkovChain()
    if chain.load(MARKOV_PATH):
        print(f"✅ Loaded model with {len(chain.starters)} patterns")
        print("\n🎲 Generations:")
        for _ in range(10):
            phrase = chain.generate(max_words=15)
            if phrase:
                print(f"   ∴ {phrase}")
    else:
        print("❌ No trained model found. Run with --train first.")


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Train Markov chain from ChromaDB')
    parser.add_argument('--train', action='store_true', help='Train from ChromaDB')
    parser.add_argument('--test', action='store_true', help='Test generation')
    parser.add_argument('--server', type=str, help='ChromaDB server URL')
    parser.add_argument('--samples', type=int, default=SAMPLE_SIZE, help='Number of chunks to sample')
    args = parser.parse_args()
    
    if args.server:
        CHROMA_SERVER = args.server
    
    if args.samples:
        SAMPLE_SIZE = args.samples
    
    if args.train:
        train_from_chroma()
    elif args.test:
        test_generation()
    else:
        parser.print_help()
        print("\nExamples:")
        print("  python3 train_markov.py --train --server http://192.168.1.100:8765")
        print("  python3 train_markov.py --test")

