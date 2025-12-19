#!/usr/bin/env python3
"""
AI Tools - Reusable AI enhancement functions for NetPet commands

Usage in commands:
    from core.ai_tools import has_ai_flag, ai_enhance_results, ai_explain

    def handle_my_command(send_msg, args):
        use_ai, clean_args = has_ai_flag(args)
        
        # Do normal command work...
        results = do_stuff(clean_args)
        
        if use_ai:
            enhanced = ai_enhance_results('target_find', results)
            send_msg(enhanced)
        else:
            send_msg(format_results(results))
"""
import os
import json
import logging
from typing import Tuple, List, Dict, Any, Optional

logger = logging.getLogger('netpet.ai_tools')

# AI Provider config
ANTHROPIC_KEY = os.getenv('ANTHROPIC_API_KEY', '')
OPENAI_KEY = os.getenv('OPENAI_API_KEY', '')


def has_ai_flag(args: str) -> Tuple[bool, str]:
    """
    Check if args contain AI flag (-A, --ai, or 🤖) and return cleaned args.
    
    Returns:
        (use_ai: bool, clean_args: str)
    """
    if not args:
        return False, ''
    
    parts = args.split()
    ai_flags = ['-A', '-a', '--ai', '🤖', '🧠', 'ai']
    
    use_ai = any(flag in parts for flag in ai_flags)
    clean_parts = [p for p in parts if p not in ai_flags]
    
    return use_ai, ' '.join(clean_parts)


def ai_enhance_results(context_type: str, data: Dict[str, Any], question: str = None) -> str:
    """
    Send results to AI for enhancement/explanation.
    
    Args:
        context_type: Type of context (target_find, devices_list, investigate, etc)
        data: The raw data/results to enhance
        question: Optional specific question to ask
        
    Returns:
        AI-enhanced response string (plain text for Telegram)
    """
    # Build prompt based on context type
    prompts = {
        'target_find': f"""You found these potential {data.get('category', 'device')} targets:
{json.dumps(data.get('candidates', []), indent=2)}

Analyze these results:
1. Which ones are most likely genuine matches and why?
2. Any false positives to watch out for?
3. Recommended next actions?

Keep response concise - this is Telegram. NO markdown, just plain text with emoji.""",

        'devices_list': f"""Here are the network devices:
{json.dumps(data.get('devices', []), indent=2)}

Analyze:
1. Any concerning patterns or anomalies?
2. Devices that seem out of place?
3. Security recommendations?

Plain text only, concise.""",

        'investigate': f"""Investigation results for device {data.get('uid', 'unknown')}:
{json.dumps(data, indent=2)}

Provide security analysis:
1. Risk assessment (low/medium/high)
2. Key findings
3. Recommended actions

Plain text, no markdown.""",

        'network_intel': f"""Network intelligence report:
{json.dumps(data, indent=2)}

Summarize:
1. What's notable or concerning?
2. Any patterns to watch?
3. Actionable insights?

Plain text, emoji OK.""",

        'generic': f"""Analyze this data and provide insights:
{json.dumps(data, indent=2)}

{question or 'What are the key takeaways?'}

Plain text only."""
    }
    
    prompt = prompts.get(context_type, prompts['generic'])
    
    # Call AI
    try:
        response = _query_ai(prompt)
        return f"🤖 AI Analysis\n\n{response}"
    except Exception as e:
        logger.error(f"AI enhancement failed: {e}")
        return f"⚠️ AI analysis unavailable: {e}"


def ai_explain(topic: str, context: Dict = None) -> str:
    """Quick AI explanation of a topic with optional context."""
    prompt = f"Explain briefly (for Telegram): {topic}"
    if context:
        prompt += f"\n\nContext: {json.dumps(context)}"
    prompt += "\n\nPlain text only, concise, emoji OK."
    
    try:
        return _query_ai(prompt)
    except Exception as e:
        return f"Could not explain: {e}"


def ai_suggest_action(situation: str, options: List[str] = None) -> str:
    """Ask AI what action to take given a situation."""
    prompt = f"Situation: {situation}\n\n"
    if options:
        prompt += f"Options: {', '.join(options)}\n\n"
    prompt += "What's the best action? Be decisive and brief. Plain text."
    
    try:
        return _query_ai(prompt)
    except Exception as e:
        return f"Could not suggest: {e}"


def _query_ai(prompt: str) -> str:
    """Internal: Query AI provider (Anthropic preferred, fallback OpenAI)."""
    if ANTHROPIC_KEY:
        return _query_anthropic(prompt)
    elif OPENAI_KEY:
        return _query_openai(prompt)
    else:
        raise ValueError("No AI API key configured. Set ANTHROPIC_API_KEY or OPENAI_API_KEY")


def _query_anthropic(prompt: str) -> str:
    """Query Anthropic Claude."""
    import anthropic
    client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text


def _query_openai(prompt: str) -> str:
    """Query OpenAI."""
    import openai
    client = openai.OpenAI(api_key=OPENAI_KEY)
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content

