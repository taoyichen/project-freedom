# Accessibility Commitment (`WCAG 2.2 Level AA/AAA`)

Accessibility in **Project Freedom** is built in from the ground up so blind, deaf, deaf-blind, motor-disabled, and voice-dictating developers can steer AI agents with zero friction:

1. **First-Class Voice-Dictation Support:** Speech-to-text phonetic slip tolerance is built directly into the core guideline ([`FREEDOM.md`](FREEDOM.md)), ensuring users who dictate via voice (including motor-disabled and hands-free users) are never penalized for phonetic transcription errors.
2. **Screen-Reader & Refreshable-Braille Safe CLI:** [`freedom_cli.py`](project_freedom/cli.py) and [`install.py`](install.py) emit clean, deterministic plain-text lines with zero ANSI cursor-spinner traps, zero color-only status indicators, and clear section headers for verbatim and associative recall.
3. **Accessible Legal & Architecture Artifacts:** Includes plain-text/braille-ready [`LEGAL_CONTRACT.txt`](LEGAL_CONTRACT.txt) and keyboard-navigable, high-contrast semantic HTML documentation in [`docs/accessible_attention_and_gate_overview.html`](docs/accessible_attention_and_gate_overview.html) (`>= 7:1` AAA contrast, semantic landmarks, and explicit data tables alongside visual diagrams).
