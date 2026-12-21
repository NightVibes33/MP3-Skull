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
