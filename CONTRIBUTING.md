# Contributing to Local Voice Studio

Thank you for your interest in contributing to **Local Voice Studio**! We welcome contributions from developers, researchers, designers, and testers.

---

## 🛠️ Development Setup

1. **Clone the Repository**:
   ```bash
   git clone https://github.com/hanzlaahmadcheema/local-voice-studio.git
   cd local-voice-studio
   ```

2. **System Dependencies**:
   Ensure system audio libraries and FFmpeg are installed:
   ```bash
   # Ubuntu / Debian
   sudo apt-get update
   sudo apt-get install -y ffmpeg libportaudio2
   ```

3. **Python Environment**:
   Python 3.10 or newer is required:
   ```bash
   # Create a virtual environment or conda environment
   python3 -m venv .venv
   source .venv/bin/activate

   # Install package in editable mode with development dependencies
   pip install -e ".[all]"
   ```

---

## 🧪 Testing & Code Quality

Before submitting a pull request, ensure all tests pass and your code complies with our style standards:

1. **Run Unit & Integration Tests**:
   ```bash
   pytest -v tests/
   ```

2. **Check Code Coverage**:
   ```bash
   pytest --cov=local_voice_studio tests/
   ```

3. **Lint & Format Check with Ruff**:
   ```bash
   ruff check src tests
   ```

---

## 📋 Pull Request Guidelines

1. **Branch Naming**:
   Use descriptive branch names:
   - `feat/feature-name`
   - `fix/bug-fix-name`
   - `docs/documentation-update`
   - `refactor/component-cleanup`

2. **Commit Standards**:
   Follow conventional commits format:
   - `feat: add audio normalizer filter`
   - `fix: resolve VU meter clip boundary`
   - `docs: update CLI benchmark numbers`

3. **Privacy & Air-Gap Enforcement**:
   - Never introduce code that phones home, emits telemetry, or queries remote servers without explicit user invocation.
   - Maintain the `local_files_only=True` offline guarantee for model loading.

---

## ⚖️ License

By contributing to Local Voice Studio, you agree that your contributions will be licensed under its [MIT License](LICENSE).
