import Combine
import SwiftUI
import AVFoundation
import CryptoKit
import ShazamKit

final class MusicPause: @unchecked Sendable {
    nonisolated static let shared = MusicPause()
    private let condition = NSCondition()
    nonisolated(unsafe) private var waiting = false
    nonisolated init() {}
    nonisolated var active: Bool { condition.lock(); defer { condition.unlock() }; return waiting }
    nonisolated func pause() {
        condition.lock()
        waiting = true
        condition.unlock()
    }
    nonisolated func resume() {
        condition.lock()
        waiting = false
        condition.broadcast()
        condition.unlock()
    }
    nonisolated func waitIfRequested() {
        condition.lock()
        defer { condition.unlock() }
        while waiting { condition.wait() }
    }
}

enum MusicJournal {
    static var history: [String] { UserDefaults.standard.stringArray(forKey: "music.history") ?? [] }
    static func record(_ songs: [SongMetadata]) {
        let line = Date().formatted() + " · " + songs.map { $0.title + " — " + $0.artist }.joined(separator: ", ")
        UserDefaults.standard.set(Array(([line] + history).prefix(100)), forKey: "music.history")
    }
}

enum MusicStorage {
    nonisolated static func room(for bytes: Int) -> Bool {
        let free = try? URL.applicationSupportDirectory.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]).volumeAvailableCapacityForImportantUsage
        return (free ?? Int64.max) - 64 * 1024 * 1024 >= Int64(bytes)
    }

    nonisolated static func size(_ folder: URL) -> Int64 {
        guard let items = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: [.fileSizeKey]) else { return 0 }
        var bytes: Int64 = 0
        for case let file as URL in items {
            bytes += Int64((try? file.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0)
        }
        return bytes
    }

    // Hash decoded samples, ignoring container tags. Only exact PCM matches are grouped.
    nonisolated static func fingerprint(_ url: URL) throws -> String {
        let file = try AVAudioFile(forReading: url)
        let format = file.processingFormat
        guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 8192) else { throw CocoaError(.fileReadCorruptFile) }
        var hash = SHA256()
        var count = 0
        while true {
            try Task.checkCancellation()
            try file.read(into: buffer)
            guard buffer.frameLength > 0 else { break }
            guard let channels = buffer.floatChannelData else { throw CocoaError(.fileReadUnknown) }
            for channel in 0..<Int(format.channelCount) {
                hash.update(bufferPointer: UnsafeRawBufferPointer(start: channels[channel], count: Int(buffer.frameLength) * MemoryLayout<Float>.size))
            }
            count += Int(buffer.frameLength)
        }
        guard count > 0 else { throw CocoaError(.fileReadCorruptFile) }
        return "\(format.sampleRate)-\(format.channelCount)-\(hash.finalize())"
    }
}

struct MusicTools: View {
    @Binding var songs: [SongMetadata]
    let busy: Bool
    @Environment(\.dismiss) private var dismiss
    @AppStorage("localQueueOnly") private var offline = false
    @AppStorage("dailyMusicBackup") private var daily = false
    @AppStorage("protectImports") private var protect = false
    @State private var message = ""
    @State private var history = MusicJournal.history
    @State private var sizes = [String]()
    @State private var artist = ""
    @State private var album = ""
    @State private var previous = [SongMetadata]()
    @State private var working = false
    @State private var undo = false
    @State private var recovery = UserDefaults.standard.string(forKey: "beforeMusicImport") ?? ""
    @State private var health = ""
    @State private var trash = [URL]()

    var body: some View {
        NavigationStack {
            List {
                Section("Import preferences") {
                    Toggle("Use local tags on import", isOn: $offline)
                    Toggle("Daily database backup", isOn: $daily)
                        .onChange(of: daily) { _, enabled in
                            DailyMusicBackup.schedule()
                            if enabled { DeviceManager.shared.dailyBackupIfNeeded() }
                        }
                    if daily { Text("iOS schedules background work. A missed backup retries on connection.").font(.caption) }
                    Toggle("Full backup before imports", isOn: $protect)
                    Text("Enable for undo. Restoring a backup also reverts later library changes.").font(.caption)
                    if !recovery.isEmpty {
                        Button("Restore pre-import backup", role: .destructive) { undo = true }
                            .disabled(working || busy)
                    }
                }
                healthSection
                editSection
                trashSection
                storageSection
            }
            .navigationTitle("Music tools")
            .toolbar { Button("Done") { dismiss() }.disabled(working) }
            .interactiveDismissDisabled(working)
            .onAppear { refresh() }
            .safeAreaInset(edge: .bottom) { MiniPlaybackBar() }
            .confirmationDialog("Replace the library with the pre-import backup? Later changes will also be reverted.", isPresented: $undo, titleVisibility: .visible) {
                Button("Restore library", role: .destructive) {
                    working = true
                    DeviceManager.shared.restoreDatabaseSnapshot(named: recovery) { ok, text in
                        DispatchQueue.main.async {
                            working = false
                            message = text
                            if ok { recovery = ""; UserDefaults.standard.removeObject(forKey: "beforeMusicImport") }
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder private var healthSection: some View {
                Section("Queue health") {
                    Text("\(songs.count) tracks · \(songs.filter { $0.artworkData == nil && $0.artworkPreviewData == nil }.count) without artwork")
                    Text("\(songs.filter { $0.lyrics?.isEmpty != false }.count) without lyrics · \(songs.filter { $0.artist == "Unknown Artist" }.count) unknown artists")
                    Button("Scan for identical audio") { scan() }.disabled(working || songs.isEmpty)
                    Button("Check device library") {
                        DeviceManager.shared.fetchExportableSongs { tracks in
                            DispatchQueue.main.async {
                                health = tracks.isEmpty ? "No device tracks returned. Check connection." : "\(tracks.count) device songs · \(tracks.filter { $0.artworkRelativePath?.isEmpty != false }.count) without artwork · \(tracks.filter { $0.durationMs <= 0 }.count) invalid durations"
                            }
                        }
                    }.disabled(busy || working)
                    if !health.isEmpty { Text(health) }
                    if working { ProgressView() }
                    if !message.isEmpty { Text(message).font(.footnote) }
                }
    }
    @ViewBuilder private var editSection: some View {
                if !songs.isEmpty {
                    batch
                    Section("Preview and edit") {
                        ForEach(songs) { song in
                            NavigationLink {
                                TrackTools(original: song) { edited, copy in
                                    guard let index = songs.firstIndex(where: { $0.id == song.id }) else { return }
                                    if copy { songs.append(edited) } else { songs[index] = edited }
                                }
                            } label: {
                                VStack(alignment: .leading) {
                                    Text(song.title)
                                    Text(song.artist).font(.caption).foregroundStyle(.secondary)
                                }
                            }
                            .swipeActions(edge: .leading) {
                                Button("Play") { play(song) }.tint(.indigo)
                            }
                            .swipeActions {
                                Button("Retry import") { retry(song) }.tint(.orange)
                            }
                        }
                    }.disabled(busy || working)
                }
    }
    @ViewBuilder private var trashSection: some View {
                if !trash.isEmpty {
                    Section("Recover deleted audio") {
                        ForEach(trash, id: \.self) { file in
                            Button("Queue " + String(file.lastPathComponent.dropFirst(37))) {
                                Task {
                                    do {
                                        let copy = MP3Import.queueDirectory.appendingPathComponent(file.lastPathComponent)
                                        try FileManager.default.createDirectory(at: MP3Import.queueDirectory, withIntermediateDirectories: true)
                                        try FileManager.default.copyItem(at: file, to: copy)
                                        let restored = try await SongMetadata.fromURL(copy)
                                        songs.append(restored)
                                        try FileManager.default.removeItem(at: file)
                                        trash.removeAll { $0 == file }
                                    } catch { message = error.localizedDescription }
                                }
                            }
                        }
                    }.disabled(busy || working)
                }
    }
    @ViewBuilder private var storageSection: some View {
                Section("Storage") {
                    ForEach(sizes, id: \.self) { Text($0) }
                    Button("Clear cached network responses") {
                        URLCache.shared.removeAllCachedResponses()
                        refresh()
                    }
                }
                Section("Successful imports") {
                    if history.isEmpty { Text("No imports recorded yet") }
                    ForEach(history.indices, id: \.self) { i in Text(history[i]).font(.footnote) }
                    Button("Clear history", role: .destructive) {
                        UserDefaults.standard.removeObject(forKey: "music.history")
                        history = []
                    }
                }
    }
    private var batch: some View {
        Section("Edit entire queue") {
            TextField("Artist (leave blank to keep)", text: $artist)
            TextField("Album (leave blank to keep)", text: $album)
            Button("Apply to \(songs.count) songs") {
                previous = songs
                for i in songs.indices {
                    if !artist.isEmpty { songs[i].artist = artist }
                    if !album.isEmpty { songs[i].album = album }
                }
            }.disabled(artist.isEmpty && album.isEmpty)
            Button("Fill missing lyrics from LRCLIB") {
                working = true
                previous = songs
                Task {
                    defer { working = false }
                    var count = 0
                    for song in previous where song.lyrics?.isEmpty != false {
                        if let lyrics = await SongMetadata.fetchLyricsFromLRCLIB(title: song.title, artist: song.artist, album: song.album, durationMs: song.durationMs),
                           let i = songs.firstIndex(where: { $0.id == song.id }) {
                            songs[i].lyrics = lyrics
                            count += 1
                        }
                    }
                    message = "Added lyrics to \(count) tracks."
                }
            }.disabled(offline)
            if !previous.isEmpty {
                Button("Undo batch edits") {
                    for old in previous {
                        if let i = songs.firstIndex(where: { $0.id == old.id }) { songs[i] = old }
                    }
                    previous = []
                }
            }
        }.disabled(busy || working)
    }

    private func play(_ song: SongMetadata) {
        do {
            try QueuePlayback.shared.play(song)
        } catch { message = error.localizedDescription }
    }

    private func retry(_ song: SongMetadata) {
        working = true
        DeviceManager.shared.injectSongs(songs: [song], progress: { _ in }) { ok in
            DispatchQueue.main.async {
                working = false
                message = ok ? "Imported " + song.title : "Could not import " + song.title
                if ok {
                    MusicJournal.record([song])
                    history = MusicJournal.history
                    songs.removeAll { $0.id == song.id }
                    MP3Import.discardCopy(song.localURL, unlessUsedBy: songs.map(\.localURL))
                }
            }
        }
    }

    private func scan() {
        working = true
        let inputs = songs.map { ($0.localURL, $0.title) }
        Task {
            message = await Task.detached(priority: .utility) {
                var seen = [String:String]()
                var duplicates = [String]()
                var failed = 0
                for (url, title) in inputs {
                    guard let key = try? MusicStorage.fingerprint(url) else { failed += 1; continue }
                    if let first = seen[key] { duplicates.append(first + " = " + title) }
                    else { seen[key] = title }
                }
                return (["\(duplicates.count) duplicate tracks · \(failed) unreadable"] + duplicates).joined(separator: "\n")
            }.value
            working = false
        }
    }

    private func refresh() {
        trash = (try? FileManager.default.contentsOfDirectory(at: URL.applicationSupportDirectory.appendingPathComponent("MusicTrash"), includingPropertiesForKeys: nil)) ?? []
        let net = Int64(URLCache.shared.currentDiskUsage)
        let audioSize = songs.reduce(Int64(0)) { $0 + Int64($1.fileSize) }
        let backup = DeviceManager.shared.snapshotsDirectoryURL
        Task {
            sizes = await Task.detached(priority: .utility) {
                let access = backup.startAccessingSecurityScopedResource()
                defer { if access { backup.stopAccessingSecurityScopedResource() } }
                let categories = [("Queued music", audioSize), ("Artwork and queue data", MusicStorage.size(URL.applicationSupportDirectory.appendingPathComponent("QueueArtwork"))), ("Trash", MusicStorage.size(URL.applicationSupportDirectory.appendingPathComponent("MusicTrash"))), ("Backups", MusicStorage.size(backup)), ("Network cache", net)]
                return categories.map { $0.0 + " · " + ByteCountFormatter.string(fromByteCount: $0.1, countStyle: .file) }
            }.value
        }
    }
}

@MainActor
final class QueuePlayback: ObservableObject {
    static let shared = QueuePlayback()
    @Published var player: AVAudioPlayer?
    @Published var title = ""
    func play(_ song: SongMetadata) throws {
        let next = try AVAudioPlayer(contentsOf: song.localURL)
        player?.stop()
        player = next
        title = song.title
        next.play()
    }
}

struct MiniPlaybackBar: View {
    @ObservedObject private var audio = QueuePlayback.shared
    var body: some View {
        if let player = audio.player {
            HStack {
                Text(audio.title).lineLimit(1)
                Spacer()
                Button("Play / pause") { if player.isPlaying { player.pause() } else { player.play() } }
                Button("Stop") { player.stop(); audio.player = nil }
            }.padding().background(.regularMaterial)
        }
    }
}
