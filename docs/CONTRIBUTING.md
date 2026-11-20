# Contributing to Talent Match

Thank you for your interest in contributing! This is primarily a portfolio/academic project, but improvements and suggestions are welcome.

## How to Contribute

### Reporting Issues

If you find a bug or have a feature suggestion:
1. Check if the issue already exists
2. Create a new issue with:
   - Clear description of the problem
   - Steps to reproduce (for bugs)
   - Expected vs actual behavior
   - Your environment (Python version, OS)

### Suggesting Enhancements

For feature requests:
- Explain the use case
- Describe the proposed solution
- Consider backwards compatibility

### Code Contributions

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Add tests if applicable
5. Update documentation
6. Commit with clear messages (`git commit -m 'feat: add amazing feature'`)
7. Push to your branch (`git push origin feature/amazing-feature`)
8. Open a Pull Request

## Development Setup
```bash
# Clone your fork
git clone https://github.com/YOUR_USERNAME/talent-match.git
cd talent-match

# Create environment
conda env create -f environment.yml
conda activate talent-match

# Create .env file
cp .env.example .env   # then add your OPENAI_API_KEY

# Run the tests (no API key or network needed: they use a fake model)
python -m pytest

# Front end
cd frontend && npm ci && npm run dev   # http://localhost:5173, proxies /api to :8000
```

The graded v0.0.1 behavior is pinned by `tests/test_v001_compat.py`. Changes to
`talent_match/core/` that alter prompts, extracted text, ranking, the summary or
the CSV will fail those tests on purpose.

## Code Style

- Follow PEP 8
- Use type hints
- Add docstrings for public functions
- Keep functions focused and small

## Commit Message Convention

- `feat:` - New feature
- `fix:` - Bug fix
- `docs:` - Documentation changes
- `refactor:` - Code refactoring
- `test:` - Adding tests
- `chore:` - Maintenance tasks

## Questions?

Feel free to open an issue for questions or reach out directly.