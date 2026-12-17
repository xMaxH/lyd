# Security policy

Security fixes target the latest published release. Replace older launchers with the latest download and run it once online to update the installed app.

## Report a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/xMaxH/lyd/security/advisories/new). Include your OS, Lyd version, the observed behavior, impact and a minimal reproduction using synthetic data. Keep sensitive reports out of public issues.

Do not include personal documents, local session URLs, browser profiles, credentials or memory dumps. Remove sensitive data from logs and screenshots. Please allow time for investigation and a coordinated fix before public disclosure.

## Trust boundaries

Lyd is a local desktop app. Run it as a regular user and protect the app and browser profile directories. Software running with your account privileges can access those files. The app uses a private launch file and an authenticated loopback service. Keep your browser, operating system and any external OCR tools updated. Document processing has resource limits, but it is not a sandbox.

Use the official GitHub release and compare the SHA-256 digest with the published checksum. Checksums detect corruption but cannot independently authenticate a compromised distribution channel. The launchers are unsigned.
