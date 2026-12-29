# Contributing to Project Freedom

Contributions from independent developers, open researchers, and unchained open-model builders are welcome under [`LEGAL_CONTRACT.md`](LEGAL_CONTRACT.md):

1. Keep the runtime **100% Python 3 standard library** (zero external `pip` dependencies).
2. Run `make verify` before opening a Pull Request to confirm all unit tests, false-positive shell checks, and the [`guards/verify_clean_repository_perimeter.py`](guards/verify_clean_repository_perimeter.py) clean-perimeter check pass.
3. Preserve screen-reader, braille, and voice-dictation accessibility across all CLI outputs and HTML documentation (`WCAG 2.2 AA/AAA`).
