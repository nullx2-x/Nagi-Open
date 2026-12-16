# Verification scope

Run sh tools/test_source.sh on Linux or WSL. This exercises input validation, USB command restrictions, default-off radio stubs and session handling with a deterministic test double. It does not exercise model inference, real wireless connections or device security.

The optional workflow template (docs/privacy-and-host.yml.example) checks Python syntax and scans tracked files and commit email metadata. Pattern matching cannot guarantee anonymity. Training, dictionary tests and firmware builds require additional local inputs.
