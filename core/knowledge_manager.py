#!/usr/bin/env python3
"""
NetPet Knowledge Manager - Multi-Collection RAG System

Organizes AI knowledge into specialized collections:
- identifications: Device fingerprints, OUI data, classification rules
- security: Network security, hardening guides, best practices
- pentest: Exploitation techniques, tools, methodologies
- esoteric: Astrology, tarot, zodiac, alchemy, Gurdjieff
- research: Bug bounty targets, active investigations, notes

Usage:
    from core.knowledge_manager import KnowledgeManager
    km = KnowledgeManager()
    
    # Add knowledge to specific category
    km.add("security", "WPA3 has Dragonblood vulnerability...")
    
    # Search specific category
    results = km.search("pentest", "how to crack WPA2")
    
    # Search all categories
    results = km.search_all("MAC randomization")
    
    # Auto-route based on query content
    results = km.smart_search("what tarot card represents transformation")
"""
import os
import logging
from typing import List, Dict, Optional, Any
from datetime import datetime
from pathlib import Path

logger = logging.getLogger('netpet.knowledge')

# Configuration
CHROMA_PATH = '/opt/netpet/data/chroma'
KNOWLEDGE_PATH = '/opt/netpet/data/knowledge'

# Collection definitions with keywords for auto-routing
COLLECTIONS = {
    'identifications': {
        'description': 'Device fingerprints, OUI data, classification signatures',
        'keywords': ['mac', 'oui', 'vendor', 'fingerprint', 'device', 'identify', 'classification']
    },
    'security': {
        'description': 'Network security, hardening, best practices',
        'keywords': ['firewall', 'hardening', 'secure', 'protection', 'encryption', 'vpn', 'tor']
    },
    'pentest': {
        'description': 'Penetration testing, exploitation, tools',
        'keywords': ['exploit', 'hack', 'crack', 'attack', 'vulnerability', 'nmap', 'metasploit', 'pentest']
    },
    'esoteric': {
        'description': 'Alchemy, magick, occult, spiritual transformation',
        'keywords': ['tarot', 'alchemy', 'gurdjieff', 'kabbalah', 'crowley', 'magick', 'occult', 'hermetic', 'golden dawn', 'thoth']
    },
    'astrology': {
        'description': 'Natal charts, transits, zodiac, planetary influences',
        'keywords': ['zodiac', 'astrology', 'moon', 'planet', 'natal', 'transit', 'horoscope', 'capricorn', 'saturn', 'sun sign', 'rising', 'ascendant']
    },
    'genekeys': {
        'description': 'Gene Keys, Human Design, I Ching wisdom',
        'keywords': ['gene key', 'genekeys', 'human design', 'i ching', 'hexagram', 'shadow', 'gift', 'siddhi']
    },
    'eastern': {
        'description': 'Eastern philosophy, Buddhism, Taoism, Vedic wisdom',
        'keywords': ['tao', 'buddha', 'vedic', 'yoga', 'chakra', 'kundalini', 'tantra', 'upanishad', 'dharma']
    },
    'research': {
        'description': 'Bug bounty, investigations, active research',
        'keywords': ['bounty', 'target', 'scope', 'finding', 'report', 'investigation', 'recon']
    },
    'general': {
        'description': 'General knowledge that doesn\'t fit elsewhere',
        'keywords': []
    }
}


class KnowledgeManager:
    """Multi-collection knowledge manager with smart routing."""
    
    def __init__(self, chroma_path: str = CHROMA_PATH):
        self.chroma_path = chroma_path
        self._client = None
        
    @property
    def client(self):
        """Lazy-load ChromaDB client."""
        if self._client is None:
            import chromadb
            self._client = chromadb.PersistentClient(path=self.chroma_path)
        return self._client
    
    def _get_collection(self, name: str):
        """Get or create a collection.

        Uses collection name directly (no prefix) to match existing collections:
        astrology, esoteric, security, genekeys, eastern, etc.
        """
        return self.client.get_or_create_collection(name)
    
    def add(self, category: str, text: str, metadata: Dict = None) -> bool:
        """Add document to specific category."""
        if category not in COLLECTIONS:
            category = 'general'
            
        collection = self._get_collection(category)
        doc_id = f"{category}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
        
        meta = metadata or {}
        meta['category'] = category
        meta['added'] = datetime.now().isoformat()
        
        collection.add(documents=[text], ids=[doc_id], metadatas=[meta])
        logger.info(f"Added document to {category}: {doc_id}")
        return True
    
    def search(self, category: str, query: str, limit: int = 5) -> List[Dict]:
        """Search specific category."""
        if category not in COLLECTIONS:
            return []
            
        collection = self._get_collection(category)
        if collection.count() == 0:
            return []
            
        results = collection.query(query_texts=[query], n_results=limit)
        return self._format_results(results, category)
    
    def search_all(self, query: str, limit: int = 3) -> List[Dict]:
        """Search all collections."""
        all_results = []
        for cat in COLLECTIONS:
            results = self.search(cat, query, limit=limit)
            all_results.extend(results)
        # Sort by relevance (distance) and limit
        all_results.sort(key=lambda x: x.get('distance', 1.0))
        return all_results[:limit * 2]
    
    def smart_search(self, query: str, limit: int = 5) -> List[Dict]:
        """Auto-detect best category based on query keywords."""
        query_lower = query.lower()
        best_cat = 'general'
        best_score = 0
        
        for cat, info in COLLECTIONS.items():
            score = sum(1 for kw in info['keywords'] if kw in query_lower)
            if score > best_score:
                best_score = score
                best_cat = cat
        
        if best_score > 0:
            logger.info(f"Smart search routed to: {best_cat}")
            return self.search(best_cat, query, limit)
        return self.search_all(query, limit)
    
    def _format_results(self, results: Dict, category: str) -> List[Dict]:
        """Format ChromaDB results."""
        formatted = []
        if results and results.get('documents'):
            docs = results['documents'][0]
            distances = results.get('distances', [[]])[0]
            metadatas = results.get('metadatas', [[]])[0]
            
            for i, doc in enumerate(docs):
                formatted.append({
                    'text': doc,
                    'category': category,
                    'distance': distances[i] if i < len(distances) else 1.0,
                    'metadata': metadatas[i] if i < len(metadatas) else {}
                })
        return formatted
    
    def get_stats(self) -> Dict[str, int]:
        """Get document counts per collection."""
        stats = {}
        for cat in COLLECTIONS:
            try:
                collection = self._get_collection(cat)
                stats[cat] = collection.count()
            except Exception:
                stats[cat] = 0
        return stats

