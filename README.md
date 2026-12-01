# Unshaken Tales studio

Automation behind the Unshaken Tales channel: short animated stories about ordinary people in hard moments and the
Stoic idea that gets them through.

A set of small Python agents (topic research, script writing, narration, animation, SEO, quality review, publishing)
runs on a schedule in GitHub Actions. This repository holds the code only. Scripts, topics, metrics and run logs are
kept encrypted outside the source tree (`nuvem/state.py`), media in the Actions cache and credentials in repository
secrets. Comments and agent instructions are partly in Portuguese.
