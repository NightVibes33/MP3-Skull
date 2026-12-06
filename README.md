# MP3 Skull

MP3 Skull is a standalone iOS app for bringing local audio into your device’s music library. Select tracks from Files, edit their tags, and organize them into playlists.

[Download MP3 Skull 2.5 Preview](https://github.com/NightVibes33/MP3-Skull/releases/tag/v2.5-mp3-skull) · [Report an issue](https://github.com/NightVibes33/MP3-Skull/issues/new)

## What you can do

- Import local tracks from the Files picker.
- Review and edit track metadata and artwork.
- Browse your library, organize playlists, and use the library backup and repair tools.
- Use the included MP3 Skull shortcut to select audio files and start an import.

## Requirements

| Item | What you need |
| --- | --- |
| iOS version | The app targets iOS 17 or newer. On-device pairing requires iOS 27 or newer. A compatible pairing file is the alternative. |
| Installation | The GitHub release is an unsigned arm64 IPA. Sign and install it with your preferred sideloading tool. |
| Local connection | Use LocalDevVPN when needed for device pairing and library access. Keep your pairing file private. |

The current release is a preview. A successful build does not guarantee that pairing, library writes, or the shortcut will work on every iOS version or signing setup. Back up your library before trying a large import.

## First import

1. Download and sign the IPA, then open **MP3 Skull**.
2. Open **Device Pairing**. On iOS 27 or newer, try on-device pairing. Otherwise, choose the manual option and select a compatible pairing file in Files.
3. From the music screen, select one local audio file, review its metadata, and start the import.
4. Verify the track appears in your library before importing a batch. You can then organize your tracks into playlists.

Only import audio you own or have permission to use.

## Shortcuts

Use the MP3 Skull shortcut from the app’s shortcut setup. It selects audio files and passes them to the app. If Shortcuts cannot find the app action, verify the app is installed and opens normally, then remove the shortcut and add it again from the installed build. If it still fails, include your iOS version and sideloading tool in the issue report.

## Build from source

You’ll need a Mac with **Xcode 26.2**, Git, Rust/rustup, and Python 3. Use a fresh checkout; the setup script fetches pinned dependencies and generates the Xcode project.

```sh
git clone https://github.com/NightVibes33/MP3-Skull.git
cd MP3-Skull
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'Pillow==12.0.0'
bash scripts/prepare-project.sh --open
```

In Xcode, select the **MusicManager** scheme and an iOS device destination. Configure your signing team to install a local build. The [Build MP3 Skull IPA workflow](https://github.com/NightVibes33/MP3-Skull/actions/workflows/build.yml) also builds an unsigned IPA on demand.

For release downloads, check the IPA against the attached `SHA256SUMS` file. On macOS, place both files in the same directory and run `shasum -a 256 -c SHA256SUMS`.

## Reporting bugs

Include the MP3 Skull build, iOS version, device model, how you installed it, and what you expected to happen. For pairing or import problems, note which step failed and whether one local track works. Redact device identifiers and account details; never attach pairing files or signing credentials.

See [Security](SECURITY.md) for sensitive reports and [Third-party notices](ThirdPartyNotices/) for source attribution and licenses.
