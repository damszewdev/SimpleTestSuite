# Test signing key

`debug.keystore` is a **public, throwaway Android debug key** committed so local
builds and GitHub Actions produce APKs with the same signature. That lets a new
test build update the previous one without uninstalling it.

- Store password: `android`
- Key alias: `androiddebugkey`
- Key password: `android`
- Valid for 10,000 days

This key is not secret and must never be used for a Play Store or production
release. For a real release, add your own keystore through GitHub Secrets or a
local `keystore.properties` file and a separate release signing config.
