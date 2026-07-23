# Security

## Supported version

Security fixes are applied to the latest release and the `main` branch.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting for this repository when available. Do not publish sensitive local paths, credentials, private skill metadata, or proprietary prompts in a public issue.

The bundled Python utilities:

- use only the Python standard library;
- read local skill metadata and user-provided JSON specifications;
- do not make network requests;
- do not execute discovered skill contents.

The catalog analyzer may expose local file paths in its output. Review logs before sharing them publicly.
