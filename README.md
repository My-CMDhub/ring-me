# Ring Dave (working title)

**A practice line for phone calls.** *Early build: nothing answers the phone yet.*

A phone call is harder in a second language. You can't see a face, the line is noisy, and nobody slows down. So you ring
Dave first: a busy tradie on a loud building site. Get five facts out of him before he hangs up: the day, the time, the
price, the address, and the one thing he needs from you.

Say "what?" and he shouts the same thing again. Ask "sorry, what time on Thursday?" and you get a straight answer.

## Run the tests

```bash
uv venv --python 3.13 && uv pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

## License

[MIT](LICENSE)
