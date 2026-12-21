"""Apply MP3 Skull runtime fixes after the pinned source and custom UI are staged."""
from pathlib import Path
import re

app = Path("ByeTunes/MusicManager")

def read(name):
    global path, source
    path = app / (name + ".swift")
    source = path.read_text()

def replace(old, new, count=1):
    global source
    if source.count(old) != count:
        raise ValueError((path, old, source.count(old)))
    source = source.replace(old, new)

def section(start, end, new):
    i = source.index(start)
    replace(source[i:source.index(end, i)], new)

def save():
    path.write_text(source)

read("MusicView")
# Progress numbers are provisional, including for playlist transactions.
replace("        var lastProcessedIndex = 0\n", "", 2)
for marker in ("if !self.isMinimalBatchInjectionMode {", "if lastProcessedIndex > 0 {"):
    pattern = r"                    " + re.escape(marker) + r"\n.*?\n                    \}\n"
    source, n = re.subn(pattern, "", source, flags=re.S)
    assert n == 2
replace("self.songs.removeAll()", r"""let sent = Set(songsToInfect.map(\.id))
                            self.songs.removeAll { sent.contains($0.id) }""", 2)
replace("                        stagedURLs.append(fallbackURL)", "                        stagedURLs.append(fallbackURL)\n                        skippedCount -= 1")
replace('                let fallbackURL = stagingDirectory', '                skippedCount += 1\n                let fallbackURL = stagingDirectory')
section("                if FileManager.default.fileExists(atPath: destination.path) {", "                try FileManager.default.copyItem(at: song.localURL", "")
replace("if !stageInputFiles {\n                    try? FileManager.default.removeItem", "if !stageInputFiles && !SongMetadata.shouldPreserveLocalFile(song.localURL) {\n                    try? FileManager.default.removeItem")
save()

read("SongMetadata")
replace("AppleMusicArtworkColors: Codable", "AppleMusicArtworkColors: Codable, Equatable")
section("        guard UserDefaults.standard.bool(forKey: \"keepDownloadedSongs\")", "\n    }", """        // Only delete disposable app copies. The user's chosen folder can change.
        let temp = FileManager.default.temporaryDirectory.resolvingSymlinksInPath().standardizedFileURL.path
        return !url.resolvingSymlinksInPath().standardizedFileURL.path.hasPrefix(temp + "/")""")
replace("Int(CMTimeGetSeconds(duration) * 1000)", "MP3Import.milliseconds(CMTimeGetSeconds(duration)) ?? 0")
save()

read("QueuePersistence")
replace("struct PersistedSong: Codable", "struct PersistedSong: Codable, Equatable")
replace("        save(persisted, forKey: musicQueueKey)", r"""        do {
            let url = queueURL
            try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
            try JSONEncoder().encode(persisted).write(to: url, options: .atomic)
            UserDefaults.standard.removeObject(forKey: musicQueueKey)
        } catch {
            Logger.shared.log("[Queue] Save failed: \(error.localizedDescription)")
        }
    }

    private static var queueURL: URL {
        URL.applicationSupportDirectory.appendingPathComponent("MP3SkullQueue-v1.json")""")
section("        guard let persisted: [PersistedSong]", "        return persisted.compactMap", """        let persisted: [PersistedSong]
        if FileManager.default.fileExists(atPath: queueURL.path) {
            do {
                persisted = try JSONDecoder().decode([PersistedSong].self, from: Data(contentsOf: queueURL))
            } catch {
                Logger.shared.log("[Queue] Could not read saved songs")
                return []
            }
        } else {
            persisted = load([PersistedSong].self, forKey: musicQueueKey) ?? []
        }
""")
replace("    static func clearMusicQueue() {", "    static func clearMusicQueue() {\n        try? FileManager.default.removeItem(at: queueURL)")
save()

read("ContentView")
section("    private var songsPersistenceSignature:", "    private func attemptAutoReconnect", """    private var songsPersistenceSignature: [PersistedSong] {
        songs.map { PersistedSong(song: $0) }
    }

""")
section("    private func cleanupLegacyImportedAudioFiles()", "    private func restorePersistedSongQueue", "")
section("        guard url.startAccessingSecurityScopedResource()", "        let destURL", """        guard url.isFileURL else { return }
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        let ext = url.pathExtension.lowercased()
        guard ["mp3", "m4a", "wav", "flac", "aiff", "opus", "m4r"].contains(ext) else {
            importError = "This audio format is unsupported."
            return
        }
""")
replace('    @State private var status = "Ready"', '    @State private var importError: String?\n    @State private var status = "Ready"')
replace("        .onOpenURL { url in", """        .alert("Import failed", isPresented: Binding(get: { importError != nil }, set: { if !$0 { importError = nil } })) {
            Button("OK") { importError = nil }
        } message: { Text(importError ?? "") }
        .onOpenURL { url in""")
replace('            Logger.shared.log("[ContentView] Error copying file:', '            importError = error.localizedDescription\n            Logger.shared.log("[ContentView] Error copying file:')
replace("                            autoInjectSongs([song])\n                        }\n                    }", """                            autoInjectSongs([song])
                        }
                    } else {
                        try? FileManager.default.removeItem(at: destURL)
                        importError = "Could not read this audio file."
                    }""")
for kind in ["Songs", "Ringtones"]:
    marker = "    private func autoInject" + kind
    start = source.index(marker)
    i = source.index("        guard manager.heartbeatReady", start)
    source = source[:i] + "        guard !isInjecting else { return }\n" + source[i:]
save()

read("ManageBackupsView")
section("        if fm.fileExists(atPath: hiddenDir.path)", "        guard let files = try? fm.contentsOfDirectory(at: backupsDir", """        let legacyDir = URL.documentsDirectory.appendingPathComponent("Playlist Backups", isDirectory: true)
        for folder in [hiddenDir, legacyDir] {
            MP3Import.migratePlaylists(from: folder, to: backupsDir)
        }

""")
save()

read("RingtonesView")
replace("durationSeconds.isNaN ? 30000 : Int(durationSeconds * 1000)", "MP3Import.milliseconds(durationSeconds) ?? 30000")
replace("        let asset = AVURLAsset(url: sourceURL)", """        let scoped = sourceURL.startAccessingSecurityScopedResource()
        defer { if scoped { sourceURL.stopAccessingSecurityScopedResource() } }
        let asset = AVURLAsset(url: sourceURL)""")
replace("        let tempDir = FileManager.default.temporaryDirectory", """        let tempDir = MP3Import.workspace()
        do { try FileManager.default.createDirectory(at: tempDir, withIntermediateDirectories: true) }
        catch { return nil }
        var keep = false
        defer { if !keep { try? FileManager.default.removeItem(at: tempDir) } }""")
replace("                 return m4rURL", "                 keep = true\n                 return m4rURL")
replace("        let songs = ringtones.map", "        let submitted = ringtones\n        let songs = submitted.map")
replace("                        ringtones.removeAll()", r"""                        let sent = Set(submitted.map(\.id))
                        ringtones.removeAll { sent.contains($0.id) }
                        for item in submitted where !SongMetadata.shouldPreserveLocalFile(item.url) {
                            try? FileManager.default.removeItem(at: item.url)
                        }""")
save()

read("MusicManagerIntents")
replace("""        if !manager.heartbeatReady {
            manager.startHeartbeat()
            try? await Task.sleep(nanoseconds: 2_000_000_000)
        }""", """        if !manager.heartbeatReady {
            let connected: Bool = await withCheckedContinuation { continuation in
                manager.startHeartbeat(forceReconnect: true) { continuation.resume(returning: $0) }
            }
            guard connected else {
                return .result(dialog: "Check your MP3 Skull pairing and LocalDevVPN, then retry.")
            }
        }
        try Task.checkCancellation()
        let workspace = MP3Import.workspace()
        defer { try? FileManager.default.removeItem(at: workspace) }""", 2)
section("            let data = file.data", "                if let song = try?", """            try Task.checkCancellation()
            do {
                let tempURL = try MP3Import.stage(file.data, named: file.filename, in: workspace)
""")
section("        let data = ringtoneFile.data", "        } catch {", """        let tempURL: URL
        do {
            tempURL = try MP3Import.stage(ringtoneFile.data, named: ringtoneFile.filename, in: workspace)
""")
replace("durationMs: 30000,", "durationMs: ringtone.durationMs,")
replace("        let count = songs.count", """        try Task.checkCancellation()
        let skipped = audioFiles.count - songs.count
        let count = songs.count""")
replace(r'            return .result(dialog: "✓ Injected \(count) song(s)")', r'''            if skipped > 0 {
                return .result(dialog: "Added \(count) song(s). Skipped \(skipped) unreadable file(s).")
            }
            return .result(dialog: "✓ Injected \(count) song(s)")''')
save()

read("iDeviceManager")
replace("        if !forceReconnect {\n            if connectionStatus", """        guard !autoReconnectSuspended else { completion?(false); return }
        if !forceReconnect && completion == nil {
            if connectionStatus""")
replace("        heartbeatSessionID &+= 1\n        refreshExpectedPairingFileState()", "        refreshExpectedPairingFileState()")
replace("        lastHeartbeatAttemptStartedAt = Date()", """        heartbeatSessionID &+= 1
        let sessionID = heartbeatSessionID
        lastHeartbeatAttemptStartedAt = Date()""")
section("        heartbeatThread = Thread {", '        heartbeatThread?.name', """        heartbeatThread = Thread {
            guard sessionID == self.heartbeatSessionID else { return }
            self.establishHeartbeat(sessionID: sessionID) { wasConnected in
                DispatchQueue.main.async {
                    guard sessionID == self.heartbeatSessionID else { return }
                    self.connectionStatus = wasConnected ? "Connection Lost" : "Connection Failed"
                    self.heartbeatReady = false
                }
            }
        }
""")
section("        DispatchQueue.global().async {\n            for _ in 0..<20", "    func stopHeartbeat()", """        // Establishment monitors the connection for its entire lifetime.
        // Resolve startup independently, on the same queue as published state.
        func checkConnection(_ remaining: Int) {
            guard sessionID == self.heartbeatSessionID else { finish(false); return }
            if self.heartbeatReady && self.hasActiveTransport { finish(true); return }
            guard remaining > 0, self.connectionStatus == "Connecting..." else {
                if self.connectionStatus == "Connecting..." { self.connectionStatus = "Connection timed out" }
                finish(false)
                return
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { checkConnection(remaining - 1) }
        }
        DispatchQueue.main.async { checkConnection(80) }
    }

""")
replace("""        heartbeatSessionID &+= 1
        resetConnectionHandles()
        DispatchQueue.main.async {
            self.connectionStatus = "Disconnected" """.rstrip(), """        heartbeatSessionID &+= 1
        let stoppedID = heartbeatSessionID
        resetConnectionHandles()
        DispatchQueue.main.async {
            guard stoppedID == self.heartbeatSessionID else { return }
            self.connectionStatus = "Disconnected" """.rstrip())
replace("""    func establishHeartbeat(_ completion: @escaping (Bool) -> Void) {
        let sessionID = heartbeatSessionID""", """    private func establishHeartbeat(sessionID: UInt64, _ completion: @escaping (Bool) -> Void) {""")
replace('        DispatchQueue.main.async {\n            self.connectionStatus = "Connected"', '        DispatchQueue.main.async {\n            guard sessionID == self.heartbeatSessionID else { return }\n            self.connectionStatus = "Connected"')
replace("                    if !self.heartbeatReady {", "                    guard sessionID == self.heartbeatSessionID else { return }\n                    if !self.heartbeatReady {")
replace("            guard marcoErr == IdeviceSuccess else {", """            guard sessionID == heartbeatSessionID else { break }
            guard marcoErr == IdeviceSuccess else {
                consecutiveReadFailures += 1
                if consecutiveReadFailures >= 3 { break }""")
replace("            if newInterval > 0 {", "            consecutiveReadFailures = 0\n            if newInterval > 0 {")
replace("        var marcoInterval: UInt64 = 10", "        var consecutiveReadFailures = 0\n        var marcoInterval: UInt64 = 10")
replace("Dictionary(uniqueKeysWithValues: artworkInfo.map { ($0.itemPid, $0) })", "Dictionary(artworkInfo.map { ($0.itemPid, $0) }, uniquingKeysWith: { _, latest in latest })")
save()

read("ByeTunesOnDevicePairing")
replace("            self?.keepAlive.stop()", "            guard let self, !self.isPairing else { return }\n            self.keepAlive.stop()")
replace("    private static let altIRKKey", """    func clearSavedPairingState() {
        guard !isPairing else { return }
        pin = nil
        status = "Not paired."
        UserDefaults.standard.removeObject(forKey: Self.altIRKKey)
    }

    private static let altIRKKey""")
save()
read("StandalonePairingImport")
replace("                .disabled(!manager.hasValidExpectedPairingFile || pairing.isPairing)\n            }", "                .disabled(pairing.isPairing)\n            }")
replace('                    message = "Local pairing', '                    pairing.clearSavedPairingState()\n                    message = "Local pairing')
section("            let scoped = url.startAccessingSecurityScopedResource()", "            manager.setAutoReconnectSuspended(true)", "")
save()

read("BackgroundMetadataFetchManager")
replace("                self.handleBackgroundProcessingTask(task as! BGProcessingTask)", """                guard let processing = task as? BGProcessingTask else {
                    task.setTaskCompleted(success: false)
                    return
                }
                self.handleBackgroundProcessingTask(processing)""")
save()

read("ByeTunesMetadataCompat")
replace("durationMs = seconds * 1000", "durationMs = MP3Import.milliseconds(Double(seconds))", 2)
replace("durationMs = seconds.intValue * 1000", "durationMs = MP3Import.milliseconds(seconds.doubleValue)", 2)
save()
print("PASS: applied MP3 Skull import, queue, backup, pairing and metadata repairs")
