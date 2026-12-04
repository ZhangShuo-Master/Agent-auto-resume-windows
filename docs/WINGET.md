# Windows Package Manager

The package identifier is `ZhangShuo-Master.AgentAutoResume`. Every installation contains the optional capabilities. On a fresh installation they are off.

After a final release, pin its published ZIP digest in `scripts/release.json`. Download the setup program’s SHA-256 sidecar into a local folder, then run the manifest generator with the release version.

```powershell
python build/winget_manifests.py --version 1.0.0 --from-dir <folder>
```

Use the generated package directory with `winget validate --manifest` before submitting it to the community repository. Generating manifests locally does not publish a package to winget.
