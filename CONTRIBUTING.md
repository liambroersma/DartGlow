# Contributing

Thanks for helping. DartGlow is a spare-time project, so small, focused changes are easiest to take.

- **Bugs and ideas:** open an [issue](https://github.com/liambroersma/DartGlow/issues). For a bug,
  say which system you use (for example Raspberry Pi OS 13 on a Pi 4), what you did and what
  happened. The system check under *Maintenance* contains no passwords or tokens and helps a lot.
- **Security problems:** see [SECURITY.md](SECURITY.md); please do not open a public issue.
- **Code:** open an issue first for anything larger than a fix, so we can agree on the approach.

## Working on the code

DartGlow is plain Python (3.11+) with `aiohttp` and `requests`, and a web app in plain JavaScript;
there is no build step. Run the tests before sending a pull request:

```bash
python -m unittest discover -s tests -v
python -m compileall -q dartglow
python scripts/test_web_browser.py   # needs playwright and chromium
```

`python scripts/fake_wled.py` pretends to be a WLED controller, and `python scripts/test_distros.py`
tests the supported Linux distributions in Docker.

Please keep in mind:

- User-facing text is English; add Dutch and German to `dartglow/static/i18n.js` as well.
- Settings are validated strictly; a new setting also goes in `config.ADDED_KEYS`.
- Never run settings or other input through a shell; use argument lists.
- Do not add files from Darts-Caller, Darts-WLED or Autodarts, or voice packs, tokens, Board IDs or
  addresses. Never copy their code; DartGlow implements their documented behavior itself.
- Files use LF line endings.

By sending a pull request you agree that your change is published under the project's
[MIT License](LICENSE).
