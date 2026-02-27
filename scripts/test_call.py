#!/usr/bin/env python3
"""Simulate an inbound call for end-to-end testing.

Supports scripted test scenarios that exercise different conversation
paths through the voice agent.
"""

import argparse
import asyncio
import json
import os
import sys

import httpx

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.config import load_config
from agent.pipeline import VoiceAgentPipeline
from agent.conversation import ConversationManager
from scheduling.factory import create_scheduling_backend
from sms.sender import SMSSender
from sms.config import SMSConfig


# Test scenarios — each is a list of caller utterances
SCENARIOS: dict[str, list[str]] = {
    "new_patient_cleaning": [
        "Hi, I'd like to schedule a teeth cleaning appointment.",
        "I'm a new patient.",
        "My name is Jane Doe.",
        "My phone number is 555-123-4567.",
        "I'd prefer sometime next week, in the morning if possible.",
        "That sounds great, I'll take the first available slot.",
        "Yes, that's correct. Please book it.",
        "Thank you, goodbye!",
    ],
    "returning_patient_toothache": [
        "Hi, I'm having a really bad toothache.",
        "It started yesterday and the pain is getting worse.",
        "I'd say the pain is about a 7 out of 10.",
        "No, there's no swelling or bleeding, just intense pain.",
        "My name is John Smith, I'm a returning patient.",
        "My number is 555-987-6543.",
        "Yes, please have the doctor call me back as soon as possible.",
        "Thank you.",
    ],
    "office_hours_inquiry": [
        "Hi, I was wondering what your office hours are?",
        "Great, are you open on Saturdays?",
        "Do you accept Delta Dental insurance?",
        "Perfect, that's all I needed. Thanks!",
    ],
    "wants_human": [
        "Hi, I need to speak with someone about my bill.",
        "I have a billing question that I'd rather discuss with a person.",
        "My name is Mary Johnson and my number is 555-456-7890.",
        "Thank you, I'll wait for the callback.",
    ],
    "life_threatening_emergency": [
        "Help! My child fell and knocked out two teeth and there's a lot of bleeding!",
        "The bleeding won't stop, I've been applying pressure for 10 minutes.",
        "He's 8 years old and he seems dizzy.",
    ],
}


async def run_scenario(scenario_name: str, verbose: bool = True) -> None:
    """Run a test call scenario through the pipeline.

    Args:
        scenario_name: Name of the scenario from SCENARIOS dict.
        verbose: Whether to print conversation details.
    """
    if scenario_name not in SCENARIOS:
        print(f"Unknown scenario: {scenario_name}")
        print(f"Available: {', '.join(SCENARIOS.keys())}")
        return

    utterances = SCENARIOS[scenario_name]
    print(f"\n{'='*60}")
    print(f"  Test Scenario: {scenario_name}")
    print(f"  Turns: {len(utterances)}")
    print(f"{'='*60}\n")

    # Initialize services
    config = load_config()
    scheduling = create_scheduling_backend()
    await scheduling.initialize()

    sms_sender = SMSSender(SMSConfig())
    # Don't initialize SMS for testing — would fail without credentials

    pipeline = VoiceAgentPipeline(
        config=config,
        scheduling=scheduling,
        sms_sender=sms_sender,
    )

    conversation = ConversationManager(
        call_id="test-call-001",
        caller_number="+15551234567",
    )

    # Initial system message
    message_history = [
        {"role": "system", "content": pipeline.get_system_prompt()},
    ]

    print("  [AGENT]: Thank you for calling. This is an AI assistant. How can I help?\n")

    for i, utterance in enumerate(utterances, 1):
        print(f"  [CALLER {i}]: {utterance}")

        try:
            response, message_history = await pipeline.process_text_turn(
                utterance, conversation, message_history
            )
            print(f"  [AGENT]:  {response}\n")
        except httpx.ConnectError:
            print("  [ERROR]: Could not connect to Ollama. Is it running?")
            print("           Start with: docker compose up -d ollama")
            break
        except Exception as e:
            print(f"  [ERROR]:  {e}\n")
            break

    # Summary
    print(f"\n{'='*60}")
    print(f"  Call Summary")
    print(f"  Duration: {conversation.get_duration_seconds()}s")
    print(f"  Outcome:  {conversation.get_outcome()}")
    print(f"  Turns:    {conversation.context.turn_count}")
    if conversation.context.appointment_id:
        print(f"  Apt ID:   {conversation.context.appointment_id}")
    if conversation.context.sms_sent:
        print(f"  SMS Sent: Yes")
    print(f"{'='*60}\n")

    await scheduling.close()


async def main():
    """Parse arguments and run the test scenario."""
    parser = argparse.ArgumentParser(description="Simulate a test call")
    parser.add_argument(
        "--scenario",
        default="new_patient_cleaning",
        choices=list(SCENARIOS.keys()),
        help="Test scenario to run",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run all test scenarios",
    )
    args = parser.parse_args()

    if args.all:
        for name in SCENARIOS:
            await run_scenario(name)
    else:
        await run_scenario(args.scenario)


if __name__ == "__main__":
    asyncio.run(main())
