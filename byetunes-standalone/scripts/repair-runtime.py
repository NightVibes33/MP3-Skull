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
    pattern = r"^( +)" + re.escape(marker) + r"\n.*?^\1\}\n"
    source, n = re.subn(pattern, "", source, flags=re.S | re.M)
    assert n == 2
assert source.count("{") == source.count("}")
assert 'showToast(title: "Injection Failed"' in source and 'showToast(title: "Playlist Failed"' in source
replace("self.songs.removeAll()", r"""let sent = Set(songsToInfect.map(\.id))
                            self.songs.removeAll { sent.contains($0.id) }""", 2)
replace("                        stagedURLs.append(fallbackURL)", "                        stagedURLs.append(fallbackURL)\n                        skippedCount -= 1")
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
replace("        var marcoInterval: UInt64 = 10", "        var health = MP3HeartbeatHealth()\n        var marcoInterval: UInt64 = 10")
section("            guard marcoErr == IdeviceSuccess else {", "            if newInterval > 0 {", """            if let error = marcoErr {
                idevice_error_free(error)
                guard sessionID == heartbeatSessionID else { break }
                let lost = health.lostConnection(busy: transferGate.busy) {
                    var probe: AfcClientHandle?
                    let failure = connectAfcClient(&probe)
                    if let failure { idevice_error_free(failure) }
                    guard let probe else { return false }
                    afc_client_free(probe)
                    return failure == nil
                }
                if lost && !transferGate.busy && sessionID == heartbeatSessionID {
                    Logger.shared.log("[Connection] Heartbeat and two independent AFC checks failed.")
                    break
                }
                Thread.sleep(forTimeInterval: 1)
                continue
            }
            guard sessionID == heartbeatSessionID else { break }
            health.received()
""")
replace("                consecutivePoloFailures += 1", """                if let poloErr { idevice_error_free(poloErr) }
                if transferGate.busy { continue }
                consecutivePoloFailures += 1""")
replace('private let BUILD_VERSION = "v2.5"', 'private let BUILD_VERSION = "v2.5.2 (15)"')
replace("        if !forceReconnect && heartbeatReady && hasActiveTransport && canStillReachDevice() {", "        if !forceReconnect && heartbeatReady && hasActiveTransport {")
replace("        if heartbeatReady && hasActiveTransport && canStillReachDevice() {", "        if heartbeatReady && hasActiveTransport {")
replace("                        idevice_error_free(readErr)\n                        completion(nil)", """                        let retry = attempt == 1 && self.isConnectionLossError(readErr)
                        idevice_error_free(readErr)
                        if retry && self.reconnectAfcClient(&afc, reason: remotePath) { continue }
                        completion(nil)""")
replace('        Logger.shared.log("[DeviceManager] AFC transport lost', """        if heartbeatReady && hasActiveTransport {
            let error = connectAfcClient(&afc)
            if error == nil && afc != nil { return true }
            if let error { idevice_error_free(error) }
            if let stale = afc { afc_client_free(stale); afc = nil }
        }
        Logger.shared.log("[DeviceManager] AFC transport lost""")
replace('            guard afc != nil else {\n                Logger.shared.log("[DeviceManager] ERROR: AFC client is nil for download")', """            guard afc != nil || self.reconnectAfcClient(&afc, reason: remotePath) else {
                Logger.shared.log("[DeviceManager] ERROR: AFC client is nil for download")""")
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

# Keep file operations conditional on a complete scan and a committed database.
read("iDeviceManager")
replace("while usedNames.contains(candidate) {", "while usedNames.contains(candidate) || fileManager.fileExists(atPath: exportDirectory.appendingPathComponent(candidate).path) {")
section("                if fileManager.fileExists(atPath: localURL.path) {\n                    try? fileManager.removeItem(at: localURL)", "                let remotePath", "")
replace("self.downloadFileFromDevice(remotePath: remotePath, localURL: localURL) { success in", "self.downloadFileFromDevice(remotePath: remotePath, localURL: localURL, allowReplacement: false) { success in")
replace("func downloadFileFromDevice(remotePath: String, localURL: URL, completion:", "func downloadFileFromDevice(remotePath: String, localURL: URL, allowReplacement: Bool = true, completion:")
replace("try self.writeDownloadedData(data, to: localURL)", "try self.writeDownloadedData(data, to: localURL, allowReplacement: allowReplacement)")
replace("func writeDownloadedData(_ data: Data, to localURL: URL)", "func writeDownloadedData(_ data: Data, to localURL: URL, allowReplacement: Bool = true)")
section("                if FileManager.default.fileExists(atPath: coordinatedURL.path)", "            } catch {", """                try data.write(to: coordinatedURL, options: allowReplacement ? .atomic : .withoutOverwriting)
""")
replace('            _ = self.sqliteExec(db, "BEGIN IMMEDIATE TRANSACTION")', '''            guard self.sqliteExec(db, "BEGIN IMMEDIATE TRANSACTION") else {
                sqlite3_close(db)
                completion(false, "Could not start the library update.")
                return
            }''', 4)
replace('''            _ = self.sqliteExec(db, success ? "COMMIT" : "ROLLBACK")
            _ = self.sqliteExec(db, "PRAGMA wal_checkpoint(TRUNCATE)")
            _ = self.sqliteExec(db, "PRAGMA journal_mode=DELETE")
            sqlite3_close(db)

            guard success else {''', '''            let finalized = self.sqliteExec(db, success ? "COMMIT" : "ROLLBACK")
                && self.sqliteExec(db, "PRAGMA wal_checkpoint(TRUNCATE)")
                && self.sqliteExec(db, "PRAGMA journal_mode=DELETE")
            let closed = sqlite3_close(db) == SQLITE_OK

            guard success && finalized && closed else {''', 4)
start = source.index("            let deleteSem = DispatchSemaphore", source.index("    func deleteExportableSong("))
stop = source.index("            var db: OpaquePointer?", start)
block = source[start:stop]
replace(block, "")
anchor = r'            completion(true, "Deleted \(song.title).")'
replace(anchor, block.replace('completion(false, "Failed to remove the song file from the device.")', 'completion(true, "Removed the library entry, but its audio file is still on the device.")') + anchor)
replace(r'''                "DELETE FROM best_artwork_token WHERE entity_pid = \(itemPid)"
            ].allSatisfy { self.sqliteExec(db, $0) }''', r'''                "DELETE FROM best_artwork_token WHERE entity_pid = \(itemPid)"
            ].enumerated().allSatisfy { index, sql in
                self.sqliteExec(db, sql) && (index != 0 || sqlite3_changes(db) == 1)
            }''')
a = source.index('label: "repair_doctor_query"')
b = source.index('        progress("Finding mismatched files...', a)
scan = source[a:b]
checked = scan.replace("                while sqlite3_step(stmt) == SQLITE_ROW {", """                var step = sqlite3_step(stmt)
                while step == SQLITE_ROW {
                    defer { step = sqlite3_step(stmt) }""").replace("""            }
            if stmt != nil { sqlite3_finalize(stmt) }""", """                let result = sqlite3_finalize(stmt)
                stmt = nil
                guard step == SQLITE_DONE, result == SQLITE_OK else { return false }
            } else { return false }""")
assert checked.count("guard step == SQLITE_DONE") == 2
for entries in ("entries", "fEntries", "artEntries", "subEntries"):
    marker = "free(" + entries + ")\n"
    i = checked.index(marker) + len(marker)
    j = checked.index("}", i) + 1
    indent = checked[i:j-1]
    checked = checked[:j] + ' else {\n' + indent + '    completion(false, "Incomplete device scan. Nothing was removed.")\n' + indent + '    return\n' + indent + '}' + checked[j:]
replace(scan, checked)
start = source.index('        progress("Cleaning orphaned storage...')
end = source.index('        progress("Cleaning database records...', start)
cleanup = source[start:end]
replace(cleanup, """        guard !dbFilenames.isEmpty || orphanedAudioPaths.isEmpty,
              !dbArtworkPaths.isEmpty || orphanedArtworkPaths.isEmpty else {
            completion(false, "The database index is empty but files exist. Nothing was removed.")
            return
        }
""")
replace('        progress("Swapping databases...", 0.95)', cleanup.replace("0.75)", "0.95)").replace("afc_remove_path(afc, path)", "afc_remove_path(finalAfc, path)").rstrip())
replace("            func executeLocalSQL(_ sql: String) {", """            var sqlOK = self.sqliteExec(db, "BEGIN IMMEDIATE TRANSACTION")
            func executeLocalSQL(_ sql: String) {
                guard sqlOK else { return }""")
replace('                    Logger.shared.log("[Doctor] SQL Error:', '                    sqlOK = false\n                    Logger.shared.log("[Doctor] SQL Error:')
replace("            for token in invalidArtworkTokens {", """            for originalToken in invalidArtworkTokens {
                let token = self.escapeSQLString(originalToken)""")
a = source.index("            var errorMsg:", source.index("            for originalToken in invalidArtworkTokens"))
b = source.index("            db = nil", a)
replace(source[a:b], """            guard sqlOK, self.sqliteExec(db, "COMMIT"),
                  self.sqliteExec(db, "PRAGMA wal_checkpoint(TRUNCATE)"),
                  self.sqliteExec(db, "PRAGMA journal_mode=DELETE"),
                  sqlite3_close(db) == SQLITE_OK else { return false }
""")
replace('        guard let finalAfc = afc, self.replaceRemoteMediaLibrary(', '''        guard !isRepairOperationCancelled(operationToken) else {
            completion(false, "Repair cancelled before database activation.")
            return
        }
        guard let finalAfc = afc, self.replaceRemoteMediaLibrary(''')
save()


read("MaintenancePanelView")
replace("ResetOnboardingFlow", "ReplayByeTunesOnboarding")
save()

read("SettingsView")
replace(".disabled(onDevicePairing.isPairing)", ".disabled(onDevicePairing.isPairing || ProcessInfo.processInfo.operatingSystemVersion.majorVersion < 27)")
replace('Text("Settings › Privacy & Security › Developer Mode › Pair with MP3 Skull")', 'Text(ProcessInfo.processInfo.operatingSystemVersion.majorVersion >= 27 ? "Settings › Privacy & Security › Developer Mode › Pair with MP3 Skull" : "Use Device Pairing below to import a pairing file.")')
save()

read("OnboardingView")
replace("if showError && manager.hasValidExpectedPairingFile {", 'if manager.hasValidExpectedPairingFile && !manager.heartbeatReady && !onDevicePairing.isPairing {')
replace('newStatus.contains("Lost")', 'newStatus.contains("Lost") || newStatus.contains("timed out")')
replace(".disabled(isConnecting || ProcessInfo", ".disabled(isConnecting || onDevicePairing.isPairing || ProcessInfo")
replace("            if isConnecting {\n                statusMessage = newStatus", "            if isConnecting || manager.hasValidExpectedPairingFile {\n                statusMessage = newStatus")
save()

read("ManualMetadataEditor")
replace("""        if let artworkData {
            updatedSong.artworkPreviewData = artworkData
        }""", "        updatedSong.artworkPreviewData = artworkData")
save()

for sheet in ("iTunesSearchSheet", "LyricsSearchSheet"):
    read(sheet)
    replace("    private func performSearch() {", """    @State private var latestSearch = UUID()
    private func performSearch() {
        let requestID = UUID()
        latestSearch = requestID
        isLoading = false""")
    replace('                            searchQuery = ""', '''                            latestSearch = UUID()
                            isLoading = false
                            searchQuery = ""''')
    i = source.index("    private func performSearch()")
    j = source.index("\n    }", i)
    old = source[i:j]
    new = old.replace("Task {", "let query = searchQuery\n        Task {").replace("query: searchQuery", "query: query")
    new = new.replace("await MainActor.run {", "await MainActor.run {\n                    guard requestID == latestSearch else { return }")
    replace(old, new)
    save()

read("ByeTunesMetadataCompat")
section("        for base in invidiousInstances.shuffled()", "    static func applyYouTubeMatch", """        // Race two providers with per-request timeouts instead of waiting for 12 retries.
        guard limit > 0 else { return [] }
        return await withTaskGroup(of: [YouTubeMetadataCandidate].self) { group in
            if let base = invidiousInstances.randomElement() {
                group.addTask { await searchInvidious(base: base, query: trimmed, limit: limit) ?? [] }
            }
            if let base = pipedInstances.randomElement() {
                group.addTask { await searchPiped(base: base, query: trimmed, limit: limit) ?? [] }
            }
            for await matches in group where !matches.isEmpty {
                group.cancelAll()
                return matches
            }
            return []
        }
    }

""")
source = source[:source.index("@MainActor\nextension DownloadViewModel")]
save()

# Preserve only the transfer types used by queue migration and metadata.
read("DownloadView")
track = source[source.index("struct DownloadTrack:"):source.index("struct DownloadAlbum:")]
support = source[source.index("enum DownloadSupport {"):]
source = """import Foundation

enum DownloadView {
    enum SearchProvider: String {
        case appleMusic, spotify, metadata, itunes, deezer
    }
}

""" + track + support[:support.index("\n}")+2] + "\n"
save()

read("ContentView")
section("struct AppUpdateInfo:", "struct ContentView:", "")
section("private struct AppUpdatePrompt:", "struct FloatingTabBar:", "")
section("    private var downloadTabIndex:", "    var body: some View", """    private var settingsTabIndex: Int { showRingtonesTab ? 2 : 1 }

""")
section('            TabBarButton(\n                icon: "arrow.down.circle"', '            TabBarButton(\n                icon: "gearshape.fill"', "")
replace('        let destURL = FileManager.default.temporaryDirectory\n            .appendingPathComponent("incoming_imports", isDirectory: true)', '''        guard ext != "m4r" else {
            importError = "Ringtone import is disabled in this version. Your file is unchanged."
            return
        }
        let destURL = MP3Import.queueDirectory''')
section('            if ext == "m4r" {', "                Task {\n                    if let song", "            do {\n")
section('                if ext == "m4r" {', '                } else if ["mp3"', '                if ext == "m4r" {\n                    importError = "Ringtone import is disabled in this version."\n')
section("    private func autoInjectRingtones(", "    private func checkPendingInjections", "")
replace("        guard !isInjecting else { return }", """        guard !isInjecting else {
            status = "Transfer in progress. New songs are waiting in the queue."
            return
        }""")
replace("        .onChange(of: songsPersistenceSignature) { _ in\n            persistSongQueue(songs)\n        }", """        .onChange(of: songsPersistenceSignature) { _, snapshot in
            QueuePersistenceStore.store(snapshot)
        }""")
section("    private func persistSongQueue(", "    private func handleIncomingFile", "")
save()

read("MusicView")
replace('FileManager.default.temporaryDirectory.appendingPathComponent("music_import_staging", isDirectory: true)', "MP3Import.queueDirectory")
replace("            guard isSupportedAudio(sourceURL) else { return }", """            guard (try? sourceURL.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) != true else { return }
            guard isSupportedAudio(sourceURL) else { skippedCount += 1; return }""")
replace('                showToast(title: title, icon: "checkmark.circle.fill")\n            } else {\n                pendingImportedSongs', '''                showToast(title: alreadyImportedCount == 0 ? "No readable audio files" : title,
                          icon: alreadyImportedCount == 0 ? "exclamationmark.triangle" : "checkmark.circle.fill")
            } else {
                pendingImportedSongs''')
replace("songs.removeAll { $0.id == song.id }", "songs.removeAll { $0.id == song.id }\n                                        MP3Import.discardCopy(song.localURL, unlessUsedBy: songs.map(\\.localURL))", 2)
replace("                                songs.removeAll()", """                                for song in songs { MP3Import.discardCopy(song.localURL, unlessUsedBy: []) }
                                songs.removeAll()""")
save()

read("SongMetadata")
replace('        return !url.resolvingSymlinksInPath().standardizedFileURL.path.hasPrefix(temp + "/")', '''        let path = url.resolvingSymlinksInPath().standardizedFileURL
        return !path.path.hasPrefix(temp + "/") && !MP3Import.ownsCopy(path)''')
save()

read("QueuePersistence")
section("    @MainActor\n    static func saveMusicQueue(", "    @MainActor\n    static func loadMusicQueue", r'''    private static let writer = DispatchQueue(label: "com.nightvibes33.mp3skull.queue", qos: .utility)
    nonisolated private static var queueURL: URL {
        URL.applicationSupportDirectory.appendingPathComponent("MP3SkullQueue-v2.plist")
    }

    @MainActor
    static func store(_ snapshot: [PersistedSong]) {
        let key = musicQueueKey
        writer.async {
            do {
                let url = queueURL
                let encoder = PropertyListEncoder()
                encoder.outputFormat = .binary
                try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
                try encoder.encode(snapshot).write(to: url, options: .atomic)
                UserDefaults.standard.removeObject(forKey: key)
            } catch {
                DispatchQueue.main.async {
                    Logger.shared.log("[Queue] Save failed: \(error.localizedDescription)")
                    NotificationCenter.default.post(name: .init("MP3QueueWriteFailed"), object: nil)
                }
            }
        }
    }

''')
replace('persisted = try JSONDecoder().decode([PersistedSong].self, from: Data(contentsOf: queueURL))','persisted = try PropertyListDecoder().decode([PersistedSong].self, from: Data(contentsOf: queueURL))')
replace("            let url = URL(fileURLWithPath: item.localURLPath)", """            var url = URL(fileURLWithPath: item.localURLPath)
            if url.deletingLastPathComponent().lastPathComponent == MP3Import.queueDirectory.lastPathComponent {
                url = MP3Import.queueDirectory.appendingPathComponent(url.lastPathComponent)
            }""")
section("        try? FileManager.default.removeItem(at: queueURL)", "    static func saveDownloadQueue", """        store([])
    }

""")
save()

read("ContentView")
replace('        .onOpenURL { url in', '''        .onReceive(NotificationCenter.default.publisher(for: .init("MP3QueueWriteFailed"))) { _ in
            importError = "Could not save your queue. Check available storage before closing MP3 Skull."
        }
        .onOpenURL { url in''')
save()


read("BackgroundMetadataFetchManager")
section("        let drain = Task { @MainActor in", "    func processPendingDownloadsInBackground", """        drainTask = Task { @MainActor in
            await drainQueue()
            task.expirationHandler = nil
            isProcessing = false
            drainTask = nil
            task.setTaskCompleted(success: !Task.isCancelled)
        }
        let running = drainTask
        task.expirationHandler = {
            running?.cancel()
        }
    }

""")
replace("        drainTask?.cancel()\n        drainTask = nil\n        isProcessing = false", "        drainTask?.cancel()")
replace("                self?.drainTask = nil\n                self?.isProcessing = false\n", "")
replace("                self?.log(\"Background task expired", "                guard self?.backgroundTaskID == expiredID else { return }\n                self?.log(\"Background task expired")
replace("            song = await persistDownloadedSongIfNeeded(song)", """            guard !Task.isCancelled else { return }
            song = await persistDownloadedSongIfNeeded(song)""")
section("            if FileManager.default.fileExists(atPath: destination.path) {", "            let source = song.localURL", "")
replace("            try? FileManager.default.removeItem(at: song.localURL)", """            if !SongMetadata.shouldPreserveLocalFile(song.localURL) {
                try? FileManager.default.removeItem(at: song.localURL)
            }""")
save()

read("iDeviceManager")
section('        let backupDBPath = finalDBPath + ".backup"', '    enum PlaylistAction', r'''        var entries: UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>?
        var count = 0
        let parent = (finalDBPath as NSString).deletingLastPathComponent
        if let error = afc_list_directory(afc, parent, &entries, &count) {
            idevice_error_free(error)
            return false
        }
        guard let list = entries else { return false }
        defer { free(entries) }
        let names = Set((0..<count).compactMap { index in list[index].map { String(cString: $0) } })
        func exists(_ path: String) -> Bool { names.contains((path as NSString).lastPathComponent) }
        guard exists(tempDBPath) else { return false }
        func move(_ from: String, _ to: String) -> Bool {
            if let error = afc_rename_path(afc, from, to) {
                idevice_error_free(error)
                Logger.shared.log("\(logContext) Could not rename \(from) to \(to)")
                return false
            }
            return true
        }
        let sidecars = [walPath, shmPath].filter(exists)
        if !exists(finalDBPath) {
            guard sidecars.isEmpty, !names.contains(where: { $0.hasPrefix((finalDBPath as NSString).lastPathComponent + ".backup") }) else { return false }
            return move(tempDBPath, finalDBPath)
        }
        return MP3Import.activate(staged: tempDBPath, live: finalDBPath, sidecars: sidecars, move: move) { old in
            if let error = afc_remove_path(afc, old) {
                idevice_error_free(error)
                Logger.shared.log("\(logContext) Retained backup \(old)")
            }
        }
    }

''')
replace("""                    _ = self.uploadDataToDevice(artworkData, remotePath: remoteArtworkPath, afc: afc, verify: false)
                    afc_client_free(afc)
                }""", """                    let sent = self.uploadDataToDevice(artworkData, remotePath: remoteArtworkPath, afc: afc, verify: true)
                    afc_client_free(afc)
                    guard sent else {
                        completion(false, "Artwork upload failed. Metadata changes were not committed.")
                        return
                    }
                } else {
                    completion(false, "No connection for artwork upload.")
                    return
                }""")
replace("            let newRemoteFilename = SongMetadata.generateRemoteFilename", """            var keepReplacement = false
            let newRemoteFilename = SongMetadata.generateRemoteFilename""")
anchor = "            let newRemoteFilename = SongMetadata.generateRemoteFilename(withExtension: newLocalURL.pathExtension)"
replace(anchor, anchor + r'''
            let replacementPath = "\(context.musicDir)/\(newRemoteFilename)"
            defer {
                if !keepReplacement {
                    self.removeFileFromDevice(remotePath: replacementPath) { ok in
                        if !ok { Logger.shared.log("[Replace] Could not remove unused replacement file") }
                    }
                }
            }''')
replace('            let oldPath = "\\(context.musicDir)/\\(original.remoteFilename)"', '''            keepReplacement = true
            let oldPath = "\\(context.musicDir)/\\(original.remoteFilename)"''')
replace("            self.removeFileFromDevice(remotePath: oldPath) { _ in removeSem.signal() }", """            var removedOriginal = false
            self.removeFileFromDevice(remotePath: oldPath) { ok in
                removedOriginal = ok
                removeSem.signal()
            }""")
replace('            completion(true, "Replaced the audio file for', '''            guard removedOriginal else {
                completion(true, "Replacement saved. The previous audio file could not be removed.")
                return
            }
            completion(true, "Replaced the audio file for''')
save()

# App and extension must agree on their build and marketing versions.
project = app.parent/"MusicManager.xcodeproj/project.pbxproj"
build = project.read_text()
assert "CURRENT_PROJECT_VERSION = 2.2;" in build
# Product version is independent of the release number.
project.write_text(build.replace("CURRENT_PROJECT_VERSION = 2.2;", "CURRENT_PROJECT_VERSION = 15;").replace("MARKETING_VERSION = 2.5;", "MARKETING_VERSION = 2.5.2;"))
extension_info = app.parent/"MusicManagerLiveActivity/Info.plist"
extension_info.write_text(extension_info.read_text().replace("ByeTunes Activity", "MP3 Skull Activity"))


# Allow signed workflow export without treating a local file as an iCloud link.
read("MusicManagerIntents")
replace("    @State private var showInstructions = false", """    @State private var showInstructions = false
    @State private var exporting = false
    private var matchesWorkflow: Bool {
        Bundle.main.bundleIdentifier == "com.nightvibes33.mp3skull"
    }""")
replace('                ShareLink(item: file) {', '''                if !matchesWorkflow {
                    Text("Your signing app changed the app ID. Use the installed MP3 Skull action below. The bundled workflow may require selecting that action again.")
                        .font(.footnote)
                        .padding(.horizontal, 16)
                }
                Button { exporting = true } label: {''')
replace('Text("Add MP3 Skull Shortcut")', 'Text("Save MP3 Skull Shortcut")')
replace('Text("Open the signed, prebuilt shortcut file.")', 'Text("Save the prebuilt workflow, then tap it in Files to add it.")')
replace('                Button {\n                    showInstructions = true', '''                .sheet(isPresented: $exporting) {
                    MP3ShortcutExporter(file: file)
                }
                ShortcutsLink(action: {})
                    .padding(.horizontal, 16)
                ShareLink(item: file) {
                    Label("Share signed shortcut", systemImage: "square.and.arrow.up")
                        .font(.footnote)
                        .padding(.horizontal, 16)
                }
                Button {
                    showInstructions = true''')
replace('Text("Tap Add MP3 Skull Shortcut. Choose Shortcuts if it appears in the share sheet. Otherwise choose Save to Files, open Files, and tap MP3 Skull.shortcut. Review the workflow and tap Add Shortcut.")', '''Text("Save MP3 Skull.shortcut and tap the saved file in Files. Review the VPN and file actions and tap Add Shortcut. If your signing app changed the app ID, use the installed Add Music to Library action in Shortcuts.")''')
source += """
private struct MP3ShortcutExporter: UIViewControllerRepresentable {
    let file: URL
    func makeUIViewController(context: Context) -> UIDocumentPickerViewController {
        UIDocumentPickerViewController(forExporting: [file], asCopy: true)
    }
    func updateUIViewController(_ controller: UIDocumentPickerViewController, context: Context) {}
}
"""
replace("                if let song = try? await SongMetadata.fromURL(tempURL) {", """                guard MP3Import.supports(tempURL) else { continue }
                if let song = try? await SongMetadata.fromURL(tempURL), song.fileSize > 0 {""")
save()

read("MusicView")
replace('            let ext = url.pathExtension.lowercased()\n            return ["mp3", "wav", "aiff", "m4a", "flac", "opus"].contains(ext)', '            MP3Import.supports(url)')
replace("        for url in urls {\n            var isDir:", """        for url in urls {
            let accessGranted = stageInputFiles && url.startAccessingSecurityScopedResource()
            defer { if accessGranted { url.stopAccessingSecurityScopedResource() } }
            var isDir:""")
for expr in ["url.startAccessingSecurityScopedResource()", "stageInputFiles ? url.startAccessingSecurityScopedResource() : false"]:
    replace("                let accessGranted = " + expr + "\n                defer { if accessGranted { url.stopAccessingSecurityScopedResource() } }\n", "")
replace("            let safeName = sourceURL.lastPathComponent", """            guard let info = try? sourceURL.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey]),
                  info.isRegularFile == true, info.fileSize != 0 else { skippedCount += 1; return }
            let safeName = sourceURL.lastPathComponent""")
save()

read("ContentView")
section('        guard ["mp3", "m4a", "wav", "flac", "aiff", "opus", "m4r"].contains(ext)', '        guard ext != "m4r"', "")
replace('        let destURL = MP3Import.queueDirectory', '''        guard MP3Import.supports(url),
              let info = try? url.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey]),
              info.isRegularFile == true, info.fileSize != 0 else {
            importError = "Choose a readable, nonempty MP3, M4A, WAV, FLAC, AIFF or Opus audio file."
            return
        }
        let destURL = MP3Import.queueDirectory''')
section('            if FileManager.default.fileExists(atPath: destURL.path) {', '            try FileManager.default.copyItem(at: url, to: destURL)', "")
save()

read("iDeviceManager")
replace('let tempDBPath = "/iTunes_Control/iTunes/MediaLibrary.sqlitedb.temp"', r'let tempDBPath = "/iTunes_Control/iTunes/MediaLibrary.sqlitedb.\(UUID().uuidString).temp"', 8)
replace('            var keepReplacement = false', '            var keepReplacement = true')
replace('            let uploaded = self.uploadFileToDevice(\n                localURL: newLocalURL,', '            keepReplacement = false\n            let uploaded = self.uploadFileToDevice(\n                localURL: newLocalURL,')
save()


read("iDeviceManager")
replace("    func injectSongs(songs:", "    private let transferGate = MP3TransferGate()\n\n    func injectSongs(songs:")
for method in ("injectSongs", "injectSongsAsPlaylist", "injectRingtones"):
    first = source.index("    func " + method + "(")
    last = source.index("\n", first)
    header = source[first:last]
    replace(header, header.replace("completion: @escaping", "completion callback: @escaping") + """
        guard let completion = transferGate.begin(callback) else {
            progress("Another transfer is in progress. Please retry once it finishes.")
            callback(false)
            return
        }""")
replace('                if self.connectionStatus == "Connecting..." { self.connectionStatus = "Connection timed out" }', '''                if self.connectionStatus == "Connecting..." {
                    self.heartbeatSessionID &+= 1
                    self.connectionStatus = "Connection timed out"
                }''')
save()
print("PASS: MP3 Skull runtime checks applied")

read("MusicView")
replace("manager.startHeartbeat(forceReconnect: true)", "manager.startHeartbeat()", 2)
save()
