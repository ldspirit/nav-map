# 0004. Voice guidance from the phone's built-in speech

- Status: Accepted
- Date: 2026-11-28
- Decided by: project owner

## Context

The requirements name open-source speech engines. The phone's built-in text-to-speech works offline at no server cost but is usually not open source.

## Decision

Use the phone's built-in text-to-speech engine for voice guidance, in French at launch, with eSpeak NG or another suitable open-source engine as a fallback.

## Conditions and consequences

- The spike verifies turn-by-turn voice guidance on representative Android phones.
- Local-language voices are a later addition and may need an open-source neural engine.
