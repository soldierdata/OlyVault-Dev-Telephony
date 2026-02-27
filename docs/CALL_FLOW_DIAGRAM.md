# Call Flow Diagram

## State Machine

```mermaid
stateDiagram-v2
    [*] --> GREETING : Call connected

    GREETING --> IDENTIFY_REASON : Greeting complete

    IDENTIFY_REASON --> COLLECT_PATIENT_INFO : Wants appointment
    IDENTIFY_REASON --> ASSESS_SEVERITY : Emergency symptoms
    IDENTIFY_REASON --> ANSWER_FROM_KB : General question
    IDENTIFY_REASON --> COLLECT_CALLBACK_INFO : Wants human

    %% Appointment Flow
    COLLECT_PATIENT_INFO --> CHECK_AVAILABILITY : Info collected
    CHECK_AVAILABILITY --> OFFER_SLOTS : Slots found
    CHECK_AVAILABILITY --> COLLECT_CALLBACK_INFO : No slots
    OFFER_SLOTS --> CONFIRM_BOOKING : Slot selected
    OFFER_SLOTS --> CHECK_AVAILABILITY : Different criteria
    CONFIRM_BOOKING --> SEND_CONFIRMATION : Confirmed
    CONFIRM_BOOKING --> OFFER_SLOTS : Changed mind
    SEND_CONFIRMATION --> ASK_IF_ANYTHING_ELSE : SMS sent
    SEND_CONFIRMATION --> FAREWELL : Done

    %% Emergency Flow
    ASSESS_SEVERITY --> DIRECT_TO_ER : Life threatening
    ASSESS_SEVERITY --> SCHEDULE_URGENT_CALLBACK : Urgent/same-day
    DIRECT_TO_ER --> FAREWELL
    SCHEDULE_URGENT_CALLBACK --> FAREWELL

    %% General Question Flow
    ANSWER_FROM_KB --> ASK_IF_ANYTHING_ELSE : Answered
    ANSWER_FROM_KB --> COLLECT_PATIENT_INFO : Wants to book
    ASK_IF_ANYTHING_ELSE --> IDENTIFY_REASON : Yes, more questions
    ASK_IF_ANYTHING_ELSE --> FAREWELL : No, done

    %% Human Request Flow
    COLLECT_CALLBACK_INFO --> LOG_FOR_STAFF : Info collected
    LOG_FOR_STAFF --> FAREWELL

    FAREWELL --> [*] : Call ends
```

## Typical Call Flows

### New Patient Booking (Happy Path)
```
1. GREETING        → "Thank you for calling Smile Dental..."
2. IDENTIFY_REASON → Caller: "I'd like to schedule a cleaning"
3. COLLECT_INFO    → Name, phone, new patient status
4. CHECK_AVAIL     → [Tool: check_available_slots]
5. OFFER_SLOTS     → "We have openings Thursday at 2:30 or Friday at 9..."
6. CONFIRM         → "Just to confirm: cleaning with Sarah on Thursday at 2:30?"
7. SEND_SMS        → [Tool: book_appointment] + [Tool: send_sms_confirmation]
8. FAREWELL        → "You're all set! Have a great day."
```

### Emergency Call
```
1. GREETING        → "Thank you for calling..."
2. IDENTIFY_REASON → Caller: "My tooth is killing me"
3. ASSESS_SEVERITY → Pain level, swelling, bleeding?
4. ESCALATE        → [Tool: escalate_to_emergency(severity=urgent)]
5. FAREWELL        → "I've flagged this. Dr. Smith will call within 1 hour."
```

### General Inquiry
```
1. GREETING        → "Thank you for calling..."
2. IDENTIFY_REASON → Caller: "What are your hours?"
3. ANSWER_FROM_KB  → "We're open Monday through Thursday 8 to 5..."
4. ANYTHING_ELSE   → "Is there anything else I can help with?"
5. FAREWELL        → "Have a great day!"
```

## Tool Call Sequence

```
Call Comes In
     │
     ▼
┌─────────────┐
│  STT        │ ← Audio stream from SIP
│  (Whisper)  │
└─────┬───────┘
      │ Text
      ▼
┌─────────────┐     ┌─────────────────┐
│  LLM        │────▶│  Tool Execution  │
│  (Ollama)   │◀────│  (Scheduling,    │
└─────┬───────┘     │   SMS, DB)       │
      │ Response    └─────────────────┘
      ▼
┌─────────────┐
│  TTS        │
│  (Kokoro)   │
└─────┬───────┘
      │ Audio
      ▼
  SIP Stream → Caller
```
