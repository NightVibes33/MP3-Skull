# MP3 Skull

Standalone iOS music library manager based on [ByeTunes](https://github.com/EduAlexxis/ByeTunes). Import local audio from Files, edit metadata, and manage playlists.

This independent build packages the music app without the Filza file manager. It includes a device-pairing screen, library backup and repair tools, and support for an MP3 Skull shortcut. It does not use the official ByeTunes download or metadata backend.

## Download

Get the unsigned IPA and checksum from [GitHub Releases](https://github.com/NightVibes33/MP3-Skull/releases).

## Compatibility

- Minimum deployment target: iOS 17. On-device pairing is designed for iOS 27; manual pairing-file import is also available.
- This is a sideloaded build. An unsigned IPA needs signing before installation.
- A successful CI build does not verify pairing, library changes, or the shortcut on a physical phone. Back up your library before testing. Import only audio you have permission to use.

## Build from source

The tracked project is a build overlay, not a pre-generated Xcode project. From the repository root on a Mac with Xcode 26.2, Rust/rustup, Git, and Python 3 with Pillow:

```sh
bash byetunes-standalone/prepare.sh
open byetunes-standalone/ByeTunes/MusicManager.xcodeproj
```

Build the MusicManager scheme. The prepare script requires a fresh checkout and retrieves the pinned ByeTunes and pairing dependencies. See the [standalone build notes](byetunes-standalone/README.md) for the exact revisions and current limitations. The shortcut requires its own signing step; its compatibility can depend on the app's signing team.

## Credits and licenses

- [ByeTunes by EduAlexxis](https://github.com/EduAlexxis/ByeTunes/tree/54491b21c9949fd0410f760cfca9e8cf11f06f1d): base app.
- [Filza-27](https://github.com/NightVibes33/Filza-27/tree/92fa69df7f08e5af617a50b25f3564a37bf5dcbc): source of the standalone app's integration patches.
- [AirCard/Airlift pairing code](https://github.com/ceoca69/erozzion-mod/tree/a8dc7e48b13e130e69c28269a43fc4a8b456952a/AirCard-iOS-main) and [idevice](https://github.com/jkcoxson/idevice): pairing and device communication.
- See [ThirdPartyNotices](ThirdPartyNotices/) and the respective dependency licenses. The upstream licenses do not cover hosted services or imply any affiliation.
