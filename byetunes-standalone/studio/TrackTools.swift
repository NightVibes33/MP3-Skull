import SwiftUI
import AVFoundation
import ShazamKit

struct TrackTools: View {
    let original: SongMetadata
    let save: (SongMetadata, Bool) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var candidate: SongMetadata?
    @State private var choices = [AppleMusicAPI.AppleMusicSong]()
    @State private var message = ""
    @State private var busy = false
    @State private var start: Double = 0
    @State private var end: Double = 0
    @State private var player: AVAudioPlayer?
    @State private var score = ""
    @AppStorage("localQueueOnly") private var offline = false

    var body: some View {
        Form {
            Section("Current tags") {
                tags(original)
                Button("Play / pause") {
                    do {
                        if player == nil { player = try AVAudioPlayer(contentsOf: original.localURL) }
                        if player?.isPlaying == true { player?.pause() } else {
                            player?.currentTime = start
                            player?.play()
                        }
                    } catch { message = error.localizedDescription }
                }
            }
            if busy { ProgressView() }
            if !message.isEmpty { Text(message) }
            if let candidate {
                Section("Proposed tags " + score) {
                    tags(candidate)
                    Button("Apply to queue") { save(candidate, false); dismiss() }
                    Button("Discard", role: .destructive) { self.candidate = nil }
                }
            }
            Section("Identify and correct") {
                Button("Clean video labels") {
                    var edited = original
                    edited.title = TrackPolicy.clean(original.title)
                    edited.artist = TrackPolicy.clean(original.artist)
                    candidate = edited
                    score = ""
                }
                Button("Swap artist and title") {
                    var edited = original
                    edited.title = TrackPolicy.clean(original.artist)
                    edited.artist = original.title
                    candidate = edited
                    score = ""
                }
                Button("Identify with Shazam") { identify() }.disabled(offline)
                Button("Find Apple Music matches and artwork") {
                    busy = true
                    Task {
                        choices = await AppleMusicAPI.shared.searchSongs(query: original.artist + " " + original.title, limit: 10)
                        message = choices.isEmpty ? "No matches found" : "Select a match to preview it."
                        busy = false
                    }
                }.disabled(offline)
                ForEach(choices) { item in
                    Button { choose(item) } label: {
                        HStack {
                            AsyncImage(url: item.attributes.artwork?.artworkURL(width: 160, height: 160)) { image in
                                image.resizable().scaledToFit()
                            } placeholder: { Color.secondary.opacity(0.12) }.frame(width: 54, height: 54)
                            Text(item.attributes.name + " · " + item.attributes.artistName)
                        }
                    }
                }
            }
            if original.durationMs > 1000 {
                Section("Trim or convert a copy") {
                    Text("Start \(start, specifier: "%.1f")s · End \(end, specifier: "%.1f")s")
                    Slider(value: $start, in: 0...Double(original.durationMs)/1000)
                    Slider(value: $end, in: 0...Double(original.durationMs)/1000)
                    Button("Add AAC / M4A copy") { export() }.disabled(end <= start)
                }
            }
        }
        .disabled(busy)
        .navigationTitle("Track tools")
        .onAppear { end = Double(original.durationMs) / 1000 }
        .onDisappear { player?.stop() }
        .interactiveDismissDisabled(busy)
    }

    private func tags(_ song: SongMetadata) -> some View {
        HStack {
            if let data = song.artworkData ?? song.artworkPreviewData, let art = UIImage(data: data) {
                Image(uiImage: art).resizable().scaledToFit().frame(width: 60, height: 60)
            }
            VStack(alignment: .leading) {
                Text(song.title).bold()
                Text(song.artist)
                Text(song.album).font(.caption)
            }
        }
    }

    private func identify() {
        busy = true
        Task {
            defer { busy = false }
            do {
                let asset = AVURLAsset(url: original.localURL)
                let clip = AVMutableComposition()
                let duration = try await asset.load(.duration)
                let length = min(10.0, duration.seconds)
                guard length.isFinite, length > 0 else { throw CocoaError(.fileReadCorruptFile) }
                try await clip.insertTimeRange(CMTimeRange(start: .zero, duration: CMTime(seconds: length, preferredTimescale: 600)), of: asset, at: .zero)
                let signature: SHSignature = try await withCheckedThrowingContinuation { continuation in
                    SHSignatureGenerator.generateSignature(from: clip) { value, error in
                        if let value { continuation.resume(returning: value) }
                        else if let error { continuation.resume(throwing: error) }
                        else { continuation.resume(throwing: CocoaError(.fileReadCorruptFile)) }
                    }
                }
                let session = SHSession()
                switch await session.result(from: signature) {
                case .match(let match):
                    guard let item = match.mediaItems.first, let title = item.title, let artist = item.artist else {
                        message = "No usable tags returned."; return
                    }
                    var edited = original
                    edited.title = title
                    edited.artist = artist
                    candidate = edited
                    score = "· Shazam"
                    message = ""
                case .noMatch: message = "Shazam found no match."
                case .error(let error, _): message = error.localizedDescription
                @unknown default: message = "Shazam unavailable"
                }
            } catch { message = error.localizedDescription }
        }
    }

    private func choose(_ item: AppleMusicAPI.AppleMusicSong) {
        busy = true
        Task {
            defer { busy = false }
            let a = item.attributes
            var edited = original
            edited.title = a.name
            edited.artist = a.artistName
            edited.album = a.albumName ?? original.album
            let n = TrackPolicy.score(original.title, original.artist, original.durationMs, a.name, a.artistName, a.durationInMillis)
            score = "· \(n)/100"
            if let url = a.artwork?.artworkURL(width: 2000, height: 2000),
               let (data, _) = try? await URLSession.shared.data(from: url), UIImage(data: data) != nil {
                edited.artworkData = data
                edited.artworkPreviewData = nil
            }
            candidate = edited
            message = n == 0 ? "Low confidence. Review before applying." : ""
        }
    }

    private func export() {
        busy = true
        Task {
            defer { busy = false }
            let destination = MP3Import.queueDirectory.appendingPathComponent(UUID().uuidString + "_clip.m4a")
            do {
                try FileManager.default.createDirectory(at: MP3Import.queueDirectory, withIntermediateDirectories: true)
                let asset = AVURLAsset(url: original.localURL)
                guard let session = AVAssetExportSession(asset: asset, presetName: AVAssetExportPresetAppleM4A) else { throw CocoaError(.fileWriteUnknown) }
                session.outputURL = destination
                session.outputFileType = .m4a
                session.timeRange = CMTimeRange(start: CMTime(seconds: start, preferredTimescale: 600), end: CMTime(seconds: end, preferredTimescale: 600))
                await session.export()
                guard session.status == .completed else { if let error = session.error { throw error }; throw CocoaError(.fileWriteUnknown) }
                var converted = try await SongMetadata.fromURL(destination)
                converted.title = original.title + (start > 0 || end < Double(original.durationMs)/1000 ? " (Trimmed)" : " (AAC)")
                converted.artist = original.artist
                converted.album = original.album
                converted.artworkData = original.artworkData
                save(converted, true)
                dismiss()
            } catch {
                try? FileManager.default.removeItem(at: destination)
                message = error.localizedDescription
            }
        }
    }
}
