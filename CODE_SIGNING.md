# Code signing policy

Free code signing provided by SignPath.io, certificate by SignPath Foundation.

LibreLions release binaries are built from the public source repository by
GitHub Actions and are submitted to SignPath for signing. A maintainer must
manually approve each signing request before a release is published.

## Roles

- Committers and reviewers: [wmrasw](https://github.com/wmrasw)
- Approvers: [wmrasw](https://github.com/wmrasw)

The project currently has a single maintainer. Multi-factor authentication is
required for GitHub and SignPath accounts.

## What is signed

- `LibreLions.exe` (the application executable);
- the final Inno Setup installer that contains the signed application.

Signing requests are limited to artifacts built from this repository by the
release workflow. The project does not sign binaries from other projects.

## Release process

1. A tag matching `v*` is pushed.
2. GitHub Actions runs the tests and builds the Windows artifacts.
3. The application executable and installer are submitted to SignPath.
4. A maintainer approves the signing request.
5. SHA-256 checksums and the signed artifacts are attached to a draft release.
6. The release is reviewed and published manually.

## Privacy policy

See [PRIVACY.md](PRIVACY.md). LibreLions does not collect or transmit personal
data, telemetry, or configuration data.

## Release downloads

See <https://github.com/wmrasw/LibreLions/releases>.
