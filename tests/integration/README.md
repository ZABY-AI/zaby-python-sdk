# Live lifecycle qualification

The framework's opt-in `sdk_live_provider_draft_and_deployed_runs` integration test
can drive an installed SDK wheel through the mounted Control API using this
repository's `lifecycle_driver.py`.

The disposable qualification runner supplies the installed Python interpreter as
`SDK_QUALIFICATION_PYTHON` and the driver path as `SDK_QUALIFICATION_DRIVER`. Set
`SDK_LIFECYCLE_MODE` to `sync` or `async`. The Rust fixture issues a bounded
workspace credential, creates worker readiness and budget bindings, starts the
actual native engine, and checks the exact draft and production results. The SDK
subprocess receives the fixture workspace credential only; the native worker
receives the authorized provider credential independently.
