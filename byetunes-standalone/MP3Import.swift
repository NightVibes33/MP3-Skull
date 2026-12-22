import Foundation

enum MP3Import {
    nonisolated static func milliseconds(_ seconds: Double) -> Int? {
        let value = seconds * 1000
        guard value.isFinite, value >= 0, value <= Double(Int32.max) else { return nil }
        return Int(value)
    }

    nonisolated static func workspace() -> URL {
        FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
    }

    nonisolated static func stage(_ bytes: Data, named name: String, in folder: URL) throws -> URL {
        guard !bytes.isEmpty, !name.isEmpty, !name.contains("/"), !name.contains("\0"),
              name != ".", name != ".." else { throw CocoaError(.fileReadCorruptFile) }
        let dir = folder.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let file = dir.appendingPathComponent(name, isDirectory: false)
        try bytes.write(to: file, options: .withoutOverwriting)
        return file
    }

    nonisolated static func migratePlaylists(from folder: URL, to target: URL) {
        let fm = FileManager.default
        guard folder.standardizedFileURL != target.standardizedFileURL,
              let files = try? fm.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.isRegularFileKey]) else { return }
        for file in files where ["m3u", "m3u8"].contains(file.pathExtension.lowercased()) {
            guard (try? file.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true else { continue }
            var destination = target.appendingPathComponent(file.lastPathComponent)
            var suffix = 1
            while fm.fileExists(atPath: destination.path) {
                destination = target.appendingPathComponent("\(file.deletingPathExtension().lastPathComponent) (recovered \(suffix)).\(file.pathExtension)")
                suffix += 1
            }
            do { try fm.moveItem(at: file, to: destination) }
            catch { continue } // Retry next time. Never remove the source folder recursively.
        }
    }
}

extension MP3Import {
    nonisolated static var queueDirectory: URL {
        URL.applicationSupportDirectory.appendingPathComponent("MP3SkullImports", isDirectory: true)
    }

    nonisolated static func ownsCopy(_ file: URL) -> Bool {
        let parent = file.resolvingSymlinksInPath().deletingLastPathComponent().standardizedFileURL
        return parent.path == queueDirectory.resolvingSymlinksInPath().standardizedFileURL.path
            && UUID(uuidString: String(file.lastPathComponent.prefix(36))) != nil
            && file.lastPathComponent.dropFirst(36).first == "_"
    }

    nonisolated static func discardCopy(_ file: URL, unlessUsedBy retained: [URL]) {
        guard ownsCopy(file), !retained.contains(file) else { return }
        try? FileManager.default.removeItem(at: file)
    }

    /// Move the database and its journals together. Roll back in reverse order
    /// if any rename fails. Never erase a backup that couldn't be restored.
    nonisolated static func activate(staged: String, live: String, sidecars: [String],
                                     move: (String, String) -> Bool, remove: (String) -> Void) -> Bool {
        let suffix = ".backup-" + UUID().uuidString
        var moved = [String]()
        for file in [live] + sidecars {
            guard move(file, file + suffix) else {
                for previous in moved.reversed() { _ = move(previous + suffix, previous) }
                return false
            }
            moved.append(file)
        }
        guard move(staged, live) else {
            for previous in moved.reversed() { _ = move(previous + suffix, previous) }
            return false
        }
        for file in moved { remove(file + suffix) }
        return true
    }
}

extension MP3Import {
    nonisolated static func supports(_ url: URL) -> Bool {
        ["mp3", "m4a", "wav", "flac", "aiff", "aif", "aifc", "opus"].contains(url.pathExtension.lowercased())
    }
}

/// One in-flight transfer across Open In, the queue and App Intents.
final class MP3TransferGate: @unchecked Sendable {
    private let lock = NSLock()
    nonisolated(unsafe) private var active: UUID?

    nonisolated func begin(_ callback: @escaping (Bool) -> Void) -> ((Bool) -> Void)? {
        let id = UUID()
        lock.lock()
        guard active == nil else { lock.unlock(); return nil }
        active = id
        lock.unlock()
        return { [self] success in
            lock.lock()
            guard active == id else { lock.unlock(); return }
            active = nil
            lock.unlock()
            callback(success)
        }
    }
}

extension MP3TransferGate {
    nonisolated var busy: Bool {
        lock.lock()
        defer { lock.unlock() }
        return active != nil
    }
}

struct MP3HeartbeatHealth {
    private var missed = 0
    private var failedChecks = 0
    mutating func received() { missed = 0; failedChecks = 0 }
    mutating func lostConnection(busy: Bool, reachable: () -> Bool) -> Bool {
        if busy { received(); return false }
        missed += 1
        guard missed >= 6 else { return false }
        missed = 0
        if reachable() { failedChecks = 0; return false }
        failedChecks += 1
        return failedChecks >= 2
    }
}
